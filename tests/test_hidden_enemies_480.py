import unittest

from rouge.data_ref.current_battle_reference import stage_reference
from rouge.engine.hidden_enemies import match_hidden


class HiddenEnemies480Tests(unittest.TestCase):
    def test_fixed_stages_use_their_exact_normal_or_emergency_total(self):
        for stage_id, base in (
            ("ro6_n_1_1", 15),
            ("ro6_e_1_1", 14),
            ("ro6_n_1_2", 18),
            ("ro6_e_1_2", 22),
            ("ro6_n_1_3", 15),
            ("ro6_e_1_3", 16),
        ):
            with self.subTest(stage=stage_id):
                stage = stage_reference(stage_id)
                result = match_hidden(stage, 0, base + 1)
                self.assertEqual(result["base_min"], base)
                self.assertEqual(result["base"], base)
                self.assertEqual(result["total"], base + 1)
                self.assertFalse(result["unique"])
                self.assertCountEqual(
                    [enemy["name"] for enemy in result["enemies"]],
                    ["鸭爵", "高普尼克", "流泪小子", "圆仔", "恶笼草"],
                )
                self.assertTrue(all(
                    any(enemy is original for original in stage["enemies"])
                    for enemy in result["enemies"]
                ))
                self.assertIsNone(match_hidden(stage, 0, base))
                self.assertEqual(match_hidden(stage, 0, base + 2)["combinations"], [(1, 0, 1)])
                self.assertIsNone(match_hidden(stage, 0, base + 3))

    def test_regular_random_sages_can_explain_lower_totals(self):
        for stage_id in ("ro6_n_1_4", "ro6_e_1_4"):
            with self.subTest(stage=stage_id):
                stage = stage_reference(stage_id)
                for base in (16, 17, 18):
                    self.assertIsNone(match_hidden(stage, 0, base))
                result = match_hidden(stage, 4, 19)
                self.assertEqual(result["base_min"], 16)
                self.assertEqual(result["base"], 18)
                self.assertEqual(len(result["enemies"]), 5)

    def test_unknown_or_invalid_inputs_produce_no_suggestion(self):
        stage = stage_reference("ro6_n_1_2")
        for killed, total in ((None, 19), (0, None), (True, 19), (-1, 19), (20, 19)):
            with self.subTest(killed=killed, total=total):
                self.assertIsNone(match_hidden(stage, killed, total))
        self.assertIsNone(match_hidden(None, 0, 19))
        self.assertIsNone(match_hidden({**stage, "source_identity": "new"}, 0, 19))
        self.assertIsNone(match_hidden(stage_reference("ro6_n_2_1"), 0, 84))
        self.assertIsNone(match_hidden(stage_reference("ro6_e_t_3"), 0, 19))

    def test_basis_and_candidates_must_still_match_the_wave_data(self):
        stage = stage_reference("ro6_n_1_2")
        stage["enemies"] = [enemy for enemy in stage["enemies"] if enemy["id"] != "enemy_2001_duckmi"]
        self.assertIsNone(match_hidden(stage, 0, 19))

        stage = stage_reference("ro6_n_1_2")
        stage["actions"] = [action for action in stage["actions"]
                            if action["raw"]["key"] != "enemy_2001_duckmi"]
        self.assertIsNone(match_hidden(stage, 0, 19))

        stage = stage_reference("ro6_n_1_2")
        next(action["raw"] for action in stage["actions"]
             if action["raw"]["key"] == "enemy_1093_ccsbr")["count"] += 1
        self.assertIsNone(match_hidden(stage, 0, 19))
