from django import template

from marketplace.releases import deliverable_file


register = template.Library()


@register.simple_tag
def has_product_entitlement(user, product):
    return deliverable_file(user, product) is not None
