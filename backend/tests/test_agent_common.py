from app.agents.common import product_name
from app.schemas import ProductCore


def core(title, brand=None):
    return ProductCore(url="https://shop.example/p", retailer="shop.example", title=title, brand=brand)


def test_the_brand_is_put_in_front_when_the_title_lacks_it():
    assert product_name(core("501 Original Jeans", "Levi's")) == "Levi's 501 Original Jeans"


def test_the_brand_is_not_repeated_when_the_title_has_it():
    assert product_name(core("Nike Air Force 1 '07 Men's Shoes", "Nike")) == "Nike Air Force 1 '07 Men's Shoes"


def test_without_a_brand_the_title_is_the_name():
    assert product_name(core("Linen shirt")) == "Linen shirt"
