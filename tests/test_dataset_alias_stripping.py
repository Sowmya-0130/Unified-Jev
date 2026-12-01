from aurix.dataset_decide import strip_dataset_name_tokens


class _Knowledge:
    def dataset_list(self):
        return [{"id": "mars_sales"}]

    def is_internal(self, dataset_id):
        return False

    def dataset_by_id(self, dataset_id):
        return {
            "id": "mars_sales",
            "name": "Mars / shelf sales",
            "aliases": ["mars_sales", "Mars / shelf sales"],
        }


def test_strips_components_of_compound_dataset_aliases_only():
    kb = _Knowledge()

    stripped = strip_dataset_name_tokens(
        kb, "What was the total delivered quantity for Mars?"
    )
    unrelated = strip_dataset_name_tokens(
        kb, "What was the total delivered quantity for Snickers?"
    )

    assert "Mars" not in stripped
    assert "Snickers" in unrelated
