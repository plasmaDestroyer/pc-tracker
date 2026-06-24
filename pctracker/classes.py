"""Component-class taxonomy: load class definitions and resolve their members."""
import tomllib

from .core import ROOT


def load_classes():
    """-> {class_id: {category, products:[name,...]}} from classes.toml."""
    with open(ROOT / "classes.toml", "rb") as f:
        rows = tomllib.load(f)["class"]
    return {c["id"]: {"category": c["category"], "products": c.get("products", [])}
            for c in rows}
