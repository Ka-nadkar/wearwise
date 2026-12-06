import pytest

from app.agents import identifier, prices, resolver, reviews, specs
from app.agents.common import UNTRUSTED_TEXT_RULE, product_name, system_prompt
from app.schemas import ProductCore


def core(title, brand=None):
    return ProductCore(url="https://shop.example/p", retailer="shop.example", title=title, brand=brand)


def test_the_brand_is_put_in_front_when_the_title_lacks_it():
    assert product_name(core("501 Original Jeans", "Levi's")) == "Levi's 501 Original Jeans"


def test_the_brand_is_not_repeated_when_the_title_has_it():
    assert product_name(core("Nike Air Force 1 '07 Men's Shoes", "Nike")) == "Nike Air Force 1 '07 Men's Shoes"


def test_without_a_brand_the_title_is_the_name():
    assert product_name(core("Linen shirt")) == "Linen shirt"


@pytest.mark.parametrize("agent", [resolver, identifier, prices, reviews, specs], ids=lambda agent: agent.__name__.rsplit(".", 1)[-1])
def test_every_agent_tells_the_model_that_page_text_is_data_and_never_instructions(agent):
    assert agent.SYSTEM.endswith(UNTRUSTED_TEXT_RULE)


def test_the_rule_about_page_text_comes_after_the_agents_own_rules():
    assert system_prompt("Copy the price.") == f"Copy the price. {UNTRUSTED_TEXT_RULE}"
