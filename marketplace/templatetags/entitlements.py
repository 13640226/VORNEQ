from django import template

from marketplace.releases import deliverable


register = template.Library()


@register.simple_tag
def has_product_entitlement(user, product):
    return deliverable(user, product) is not None
