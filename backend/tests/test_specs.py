"""Tests for the specs agent: an item is shown only when the product page really contains it."""
import pytest

from app.agents.specs import NOTHING_FOUND, build_prompt, run_specs, verify_sizes, verify_specs
from app.llm_schemas import SpecExtraction
from app.schemas import ProductCore
from tests.fakes import FakeLLM

CORE = ProductCore(url="https://www.levi.example/501", retailer="levi.example", title="501 Original Jeans")

PAGE = (
    "501 Original Jeans. Select size: 28 30 32 34 36. "
    "Materials: 99% cotton, 1% elastane. "
    "Machine wash cold, tumble dry low. Straight fit. Made in Portugal. "
    "Five pockets and a button fly. Free returns."
)


def spec(**changes) -> SpecExtraction:
    values = {
        "materials": [],
        "sizes": [],
        "care": [],
        "fit": None,
        "origin": None,
        "features": [],
    }
    values.update(changes)
    return SpecExtraction(**values)


def test_items_found_on_the_page_are_kept():
    panel = verify_specs(
        PAGE,
        spec(
            materials=["99% cotton", "1% elastane"],
            sizes=["28", "32"],
            care=["Machine wash cold", "Tumble dry low"],
            fit="Straight fit",
            origin="Made in Portugal",
            features=["Five pockets", "Button fly"],
        ),
    )
    assert panel.status == "ok"
    assert panel.materials == ["99% cotton", "1% elastane"]
    assert panel.sizes == ["28", "32"]
    assert panel.care == ["Machine wash cold", "Tumble dry low"]
    assert (panel.fit, panel.origin) == ("Straight fit", "Made in Portugal")
    assert panel.features == ["Five pockets", "Button fly"]


def test_invented_items_are_dropped():
    panel = verify_specs(
        PAGE,
        spec(
            materials=["99% cotton", "100% silk"],
            care=["Dry clean only"],
            fit="Slim fit",
            origin="Made in Italy",
            features=["Waterproof membrane"],
        ),
    )
    assert panel.materials == ["99% cotton"]
    assert panel.care == []
    assert (panel.fit, panel.origin, panel.features) == (None, None, [])


def test_a_material_with_the_wrong_percentage_is_dropped_although_the_fibre_is_on_the_page():
    assert verify_specs(PAGE, spec(materials=["95% cotton", "99% cotton"])).materials == ["99% cotton"]


def test_repeated_items_are_shown_once_and_lists_are_capped():
    repeated = verify_specs(PAGE, spec(materials=["99% cotton", "99% Cotton", " 99%  cotton "]))
    assert repeated.materials == ["99% cotton"]
    page = " ".join(f"Feature {word}." for word in "alpha bravo charlie delta echo foxtrot golf hotel india juliet".split())
    many = [f"Feature {word}" for word in "alpha bravo charlie delta echo foxtrot golf hotel india juliet".split()]
    assert len(verify_specs(page, spec(features=many)).features) == 8


def test_a_page_with_nothing_verifiable_says_so():
    panel = verify_specs(PAGE, spec(materials=["100% silk"], fit="Slim fit"))
    assert panel.status == "insufficient_data"
    assert panel.message == NOTHING_FOUND


def test_a_single_letter_size_must_stand_alone_on_the_page():
    page = "Select size: XS S M L. Free delivery on Nike's shoes."
    assert verify_sizes(["S", "M", "XL"], page) == ["S", "M"]  # "XL" is nowhere on the page


def test_a_letter_size_is_not_found_inside_words_or_possessives():
    page = "Choose your size. Shoes by Nike's design team. Available in M and L."
    assert verify_sizes(["S", "s", "M"], page) == ["M"]  # "S" is in "Shoes", "s" is in "Nike's"


def test_the_s_of_an_upper_case_possessive_is_not_a_size():
    page = "SELECT SIZE. MEN'S SHOES. WOMEN’S RUNNING. Available in M and L."
    assert verify_sizes(["S", "M"], page) == ["M"]


@pytest.mark.parametrize(
    ("sizes", "expected"),
    [
        (["10", "10.5"], ["10.5"]),  # "10" is only part of "10.5"
        (["5", "10.5"], ["10.5"]),  # "5" is only the tail of "10.5"
        (["42", "43"], ["42"]),
    ],
)
def test_numeric_sizes_are_not_found_inside_longer_numbers(sizes, expected):
    page = "Select size: 10.5 and 42 are available"
    assert verify_sizes(sizes, page) == expected


def test_a_page_that_never_mentions_sizes_has_no_sizes():
    assert verify_sizes(["S", "M"], "Soft cotton tee in M and S shapes, 100% cotton.") == []


def test_sizes_on_a_german_page_are_found_too():
    assert verify_sizes(["M", "L"], "Größe wählen: S M L") == ["M", "L"]


def test_sizes_are_listed_once_and_capped():
    page = "Size " + " ".join(str(n) for n in range(30, 70)) + "."
    sizes = ["32", "32", *[str(n) for n in range(30, 70)]]
    result = verify_sizes(sizes, page)
    assert result[0] == "32" and result.count("32") == 1
    assert len(result) == 20


def test_the_prompt_names_the_product_and_carries_the_page_text():
    prompt = build_prompt(CORE, PAGE)
    assert "501 Original Jeans" in prompt and "99% cotton" in prompt


async def test_run_specs_asks_gemini_once_and_returns_only_what_the_page_supports():
    llm = FakeLLM({"specs": spec(materials=["99% cotton", "100% silk"], sizes=["30", "XXL"], origin="Made in Portugal")})
    panel = await run_specs(CORE, PAGE, llm)
    assert panel.materials == ["99% cotton"] and panel.sizes == ["30"] and panel.origin == "Made in Portugal"
    assert llm.tasks() == ["specs"]
    assert "Machine wash cold" in llm.calls[0]["prompt"]


async def test_details_read_off_another_shops_page_name_that_page():
    core = CORE.model_copy(update={"identified_from": "https://www.denimshop.example/501"})
    panel = await run_specs(core, PAGE, FakeLLM({"specs": spec(materials=["99% cotton"])}))
    assert panel.source_url == "https://www.denimshop.example/501"
    empty = await run_specs(core, PAGE, FakeLLM({"specs": spec()}))
    assert empty.status == "insufficient_data" and empty.source_url is None
    assert (await run_specs(CORE, PAGE, FakeLLM({"specs": spec(materials=["99% cotton"])}))).source_url is None
