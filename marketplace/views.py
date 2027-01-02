"""
Views for the Saman Kherad Marketplace.

سامان خرد — بازار دیجیتال

Includes:
- Public marketplace
- Product detail
- Seller dashboard
- Product creation
- Product editing
- Staff review queue
- Product moderation
"""

from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, OuterRef, Q, Subquery
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

# Marketplace UI V2: bounded, allowlisted sort keys (never raw order_by input).
MAX_QUERY_LENGTH = 100
SORT_OPTIONS = (
    ("newest", gettext_lazy("Newest"), ("-published_at", "-created_at")),
    ("title", gettext_lazy("Title A–Z"), ("title", "-published_at")),
    ("price_low", gettext_lazy("Free first"), ("price", "-published_at")),
)
_SORT_ORDER = {key: order for key, _label, order in SORT_OPTIONS}

from .forms import ProductForm, ProductReviewForm
from .models import DeliveryHold, Product, ProductReview
from .releases import ReleaseFileChanged, ReleaseFileUnavailable, record_release, stop_delivery
# Historical benchmark/smoke fixtures may already be published in older
# databases; public views use the shared visibility selector (no mutation).
from .selectors import public_products as _public_products


# ============================================================
# PUBLIC MARKETPLACE
# ============================================================

def index(request):
    """
    Display publicly available marketplace products.

    A product is public only when:
    - status == approved
    - is_published == True
    """

    query = request.GET.get(
        "q",
        "",
    ).strip()[:MAX_QUERY_LENGTH]

    category = request.GET.get(
        "category",
        "",
    ).strip()


    # --------------------------------------------------------
    # Public products
    # --------------------------------------------------------

    products = _public_products()


    # --------------------------------------------------------
    # Search
    # --------------------------------------------------------

    if query:

        products = products.filter(

            Q(
                title__icontains=query,
            )

            | Q(
                short_description__icontains=query,
            )

            | Q(
                description__icontains=query,
            )

            | Q(
                tags__icontains=query,
            )

            | Q(
                seller__first_name__icontains=query,
            )

            | Q(
                seller__last_name__icontains=query,
            )
        )


    # --------------------------------------------------------
    # Category filter
    # --------------------------------------------------------

    valid_categories = {
        value
        for value, label in Product.CATEGORY_CHOICES
    }

    if category in valid_categories:

        products = products.filter(
            category=category,
        )

    else:
        category = ""


    # --------------------------------------------------------
    # Ordering
    # --------------------------------------------------------

    sort = request.GET.get("sort", "newest")
    if sort not in _SORT_ORDER:
        sort = "newest"
    products = products.order_by(*_SORT_ORDER[sort], "pk")


    # --------------------------------------------------------
    # Pagination
    # --------------------------------------------------------

    paginator = Paginator(
        products,
        9,
    )

    page_obj = paginator.get_page(
        request.GET.get("page"),
    )


    # --------------------------------------------------------
    # Context
    # --------------------------------------------------------

    context = {
        "products": page_obj,
        "page_obj": page_obj,
        "paginator": paginator,

        "query": query,
        "category": category,
        "sort": sort,
        "sort_options": [(key, label) for key, label, _order in SORT_OPTIONS],
        "has_filters": bool(query or category),
        "max_query_length": MAX_QUERY_LENGTH,

        "categories": Product.CATEGORY_CHOICES,
    }


    return render(
        request,
        "marketplace/index.html",
        context,
    )


# ============================================================
# PRODUCT DETAIL
# ============================================================

def detail(request, slug):
    """
    Display a publicly available product.
    """

    product = get_object_or_404(_public_products(), slug=slug)


    context = {
        "product": product,
    }


    return render(
        request,
        "marketplace/detail.html",
        context,
    )


# ============================================================
# SELLER DASHBOARD
# ============================================================

@login_required
def seller_dashboard(request):
    """
    Display the current seller's products.

    Product creation and editing use separate views.
    """

    latest_review = (
        ProductReview.objects
        .filter(product=OuterRef("pk"))
        .order_by("-reviewed_at", "-pk")
    )
    products = (
        Product.objects
        .filter(
            seller=request.user,
        )
        .annotate(
            latest_decision=Subquery(latest_review.values("decision")[:1]),
            latest_reviewed_at=Subquery(latest_review.values("reviewed_at")[:1]),
        )
        .order_by(
            "-created_at",
        )
    )
    counts = Product.objects.filter(seller=request.user).aggregate(
        total=Count("pk"),
        pending=Count("pk", filter=Q(status=Product.STATUS_PENDING)),
        approved=Count("pk", filter=Q(status=Product.STATUS_APPROVED)),
        rejected=Count("pk", filter=Q(status=Product.STATUS_REJECTED)),
        published=Count("pk", filter=Q(status=Product.STATUS_APPROVED, is_published=True)),
    )


    context = {
        "products": products,
        "counts": counts,
        "decision_labels": dict(ProductReview.DECISION_CHOICES),
    }


    return render(
        request,
        "marketplace/seller_dashboard.html",
        context,
    )


# ============================================================
# CREATE PRODUCT
# ============================================================

@login_required
def product_create(request):
    """
    Allow an authenticated seller to submit a new product.

    Sellers cannot set:
    - seller
    - status
    - is_published
    - publication timestamps
    """

    if request.method == "POST":

        form = ProductForm(
            request.POST,
            request.FILES,
        )


        if form.is_valid():

            product = form.save(
                commit=False,
            )

            product.seller = request.user

            product.status = (
                Product.STATUS_PENDING
            )

            product.is_published = False

            product.published_at = None

            product.save()


            messages.success(
                request,
                _(
                    "Your product was submitted "
                    "for review."
                ),
            )


            return redirect(
                "marketplace:seller_dashboard"
            )


    else:

        form = ProductForm()


    context = {
        "form": form,
        "mode": "create",
    }


    return render(
        request,
        "marketplace/product_form.html",
        context,
    )


# ============================================================
# EDIT PRODUCT
# ============================================================

@login_required
@transaction.atomic
def product_edit(request, pk):
    """
    Allow sellers to edit only their own product.

    Every seller edit returns the product to moderation.
    """

    products = Product.objects.all()
    if request.method == "POST":
        products = products.select_for_update()

    product = get_object_or_404(
        products,
        pk=pk,
        seller=request.user,
    )


    if request.method == "POST":

        form = ProductForm(
            request.POST,
            request.FILES,
            instance=product,
        )


        if form.is_valid():

            product = form.save(
                commit=False,
            )


            # ------------------------------------------------
            # Editing invalidates previous public approval.
            # ------------------------------------------------

            product.status = (
                Product.STATUS_PENDING
            )

            product.is_published = False

            product.published_at = None

            product.save()


            messages.success(
                request,
                _(
                    "Your changes were saved. "
                    "The product has been returned "
                    "to the review queue."
                ),
            )


            return redirect(
                "marketplace:seller_dashboard"
            )


    else:

        form = ProductForm(
            instance=product,
        )


    context = {
        "form": form,
        "product": product,
        "mode": "edit",
    }


    return render(
        request,
        "marketplace/product_form.html",
        context,
    )


# ============================================================
# REVIEW QUEUE
# ============================================================

@staff_member_required
def review_queue(request):
    """
    Display products waiting for moderation.
    """

    pending_products = (
        Product.objects
        .filter(
            status=Product.STATUS_PENDING,
        )
        .select_related(
            "seller",
        )
        .order_by(
            "created_at",
        )
    )


    paginator = Paginator(
        pending_products,
        20,
    )

    page_obj = paginator.get_page(
        request.GET.get("page"),
    )


    context = {
        "pending_products": page_obj,
        "page_obj": page_obj,
    }


    return render(
        request,
        "marketplace/review_queue.html",
        context,
    )


# ============================================================
# REVIEW PRODUCT
# ============================================================

@staff_member_required
@transaction.atomic
def review_product(request, pk):
    """
    Review one pending product.

    The decision is taken exclusively from ProductReviewForm
    and is submitted via POST.
    """

    # Locked, so the seller cannot exchange text or file while the decision is saved.
    products = Product.objects.select_related("seller")
    if request.method == "POST":
        products = products.select_for_update(of=("self",))

    product = get_object_or_404(
        products,
        pk=pk,
        status=Product.STATUS_PENDING,
    )


    if request.method == "POST":

        review_form = ProductReviewForm(
            request.POST,
            product=product,
            moderator=request.user,
        )


        if review_form.is_valid():

            with transaction.atomic():

                # --------------------------------------------
                # Save immutable review history
                # --------------------------------------------

                review = review_form.save(
                    commit=False,
                )

                review.product = product

                review.moderator = request.user

                review.save()


                decision = review.decision


                # --------------------------------------------
                # APPROVED
                # --------------------------------------------

                if (
                    decision
                    == ProductReview.DECISION_APPROVED
                ):

                    product.status = (
                        Product.STATUS_APPROVED
                    )

                    # Approval does not automatically publish.
                    product.is_published = False

                    product.published_at = None


                    messages.success(
                        request,
                        _(
                            "The product was approved. "
                            "It can now be published "
                            "by an administrator."
                        ),
                    )


                # --------------------------------------------
                # REJECTED
                # --------------------------------------------

                elif (
                    decision
                    == ProductReview.DECISION_REJECTED
                ):

                    product.status = (
                        Product.STATUS_REJECTED
                    )

                    product.is_published = False

                    product.published_at = None


                    messages.warning(
                        request,
                        _(
                            "The product was rejected."
                        ),
                    )


                # --------------------------------------------
                # CHANGES REQUESTED
                # --------------------------------------------

                elif (
                    decision
                    == ProductReview.DECISION_CHANGES
                ):

                    # Keep it out of the public marketplace.
                    # Rejected state allows the seller to
                    # clearly see that action is required.

                    product.status = (
                        Product.STATUS_REJECTED
                    )

                    product.is_published = False

                    product.published_at = None


                    messages.info(
                        request,
                        _(
                            "Changes were requested "
                            "from the seller."
                        ),
                    )


                product.save()

                if decision == ProductReview.DECISION_APPROVED:
                    try:
                        # A failed release also takes back review, status and message.
                        with transaction.atomic():
                            record_release(product.pk, actor=request.user, seen=review_form.snapshot)
                    except (ReleaseFileChanged, ReleaseFileUnavailable) as error:
                        transaction.set_rollback(True)
                        list(messages.get_messages(request))
                        messages.error(request, _("The file could not be read, so nothing was approved.")
                                       if isinstance(error, ReleaseFileUnavailable) else
                                       _("The file is not the one you reviewed, so nothing was approved. Please check it again."))
                        return redirect("marketplace:review_product", pk=product.pk)
                elif review_form.cleaned_data.get("stop_delivery"):
                    stop_delivery(actor=request.user, product_ids=[product.pk], reason=DeliveryHold.MODERATION)


            return redirect(
                "marketplace:review_queue"
            )


    else:

        review_form = ProductReviewForm(product=product, moderator=request.user)


    # --------------------------------------------------------
    # Previous moderation history
    # --------------------------------------------------------

    review_history = (
        product.reviews
        .select_related(
            "moderator",
        )
        .order_by(
            "-reviewed_at",
        )
    )


    context = {
        "product": product,
        "review_form": review_form,
        "review_history": review_history,
    }


    return render(
        request,
        "marketplace/review_form.html",
        context,
    )