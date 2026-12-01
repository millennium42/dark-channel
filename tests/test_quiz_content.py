import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import quiz_content


class QuizContentTests(unittest.TestCase):
    def test_catalog_has_distinct_episodes_and_valid_shapes(self):
        capacity = quiz_content.catalog_capacity()
        self.assertGreaterEqual(capacity["short"], 42)
        self.assertGreaterEqual(capacity["long"], 4)
        all_episodes = [
            quiz_content.build_episode(position, variant)
            for variant, count in capacity.items()
            for position in range(1, count + 1)
        ]
        items = [item for episode in all_episodes for item in episode["items"]]
        self.assertEqual(len({episode["id"] for episode in all_episodes}), len(all_episodes))
        self.assertEqual(len({item["id"] for item in items}), len(items))

        for episode in all_episodes:
            with self.subTest(episode=episode["id"]):
                self.assertEqual(len(episode["items"]), 1 if episode["variant"] == "short" else 5)
                for item in episode["items"]:
                    self.assertIn(item["source"], episode["description"])
                    self.assertNotIn(item["answer"].casefold(), item["question"].casefold())
                    if item["kind"] == "map":
                        self.assertIn("Natural Earth", episode["description"])
                        self.assertTrue(item["outline"])
                        for ring in item["outline"]:
                            self.assertGreaterEqual(len(ring), 4)
                            self.assertEqual(ring[0], ring[-1])
                            self.assertTrue(all(0 <= x <= 1 and 0 <= y <= 1 for x, y in ring))
                    else:
                        self.assertIsNone(item["outline"])

    def test_official_answer_and_map_clues_are_preserved(self):
        episode = quiz_content.build_episode(1)
        self.assertEqual(episode["id"], "geo-short-uf-sc")
        item = episode["items"][0]
        self.assertEqual(item["answer"], "Santa Catarina")
        self.assertEqual(item["clues"][2], "Florianópolis é a capital.")
        self.assertEqual(item["kind"], "map")

    def test_input_and_catalog_exhaustion(self):
        for value in (0, -1, True, 1.0, "1"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                quiz_content.build_episode(value)

        with self.assertRaises(ValueError):
            quiz_content.build_episode(1, "live")

        for variant, size in quiz_content.catalog_capacity().items():
            with self.subTest(variant=variant), self.assertRaises(quiz_content.CatalogExhausted):
                quiz_content.build_episode(size + 1, variant)

    def test_appending_keeps_ids_and_rejects_duplicates(self):
        first = quiz_content.build_episode(1)
        row = (
            "short\tpais-fr\t\tTeste de acréscimo de pauta\tQual país fica a leste do Atlântico e tem Paris como capital?"
            "\tEstá na Europa ocidental.\tTambém tem litoral no Mediterrâneo.\tParis é a capital."
            "\tFrança\tAs duas costas do território europeu ficam em mares diferentes.\tonu\n"
        )
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory)
            shutil.copy(quiz_content.DATA / "brazil_outlines.json", path)
            catalog = shutil.copy(quiz_content.DATA / "quiz_catalog.tsv", path)
            with patch.object(quiz_content, "DATA", path):
                next_position = quiz_content.catalog_capacity()["short"] + 1
                with open(catalog, "a", encoding="utf-8") as file:
                    file.write(row)
                self.assertEqual(quiz_content.build_episode(1), first)
                self.assertEqual(quiz_content.build_episode(next_position)["id"], "geo-short-pais-fr")
                with open(catalog, "a", encoding="utf-8") as file:
                    file.write(row)
                with self.assertRaisesRegex(ValueError, "Pergunta repetida"):
                    quiz_content.build_episode(1)


if __name__ == "__main__":
    unittest.main()
