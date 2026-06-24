"""Source adapters. Each yields ProductPrice; registered by store-platform type."""
from .shopify import shopify
from .woocommerce import woocommerce

COLLECTORS = {"shopify": shopify, "woocommerce": woocommerce}
