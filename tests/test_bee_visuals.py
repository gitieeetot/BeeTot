import unittest
from types import SimpleNamespace

from bee.robot import (
    BEE_PIXEL_SIZE,
    BEE_DIRECTION_IMAGES,
    BEE_DIRECTION_NAMES,
    BEE_DIRECTION_SPRITES,
    BEE_SPRITE,
    HiveDockWidget,
    RobotWidget,
    _direction_from_vector,
)


class BeeVisualTests(unittest.TestCase):
    def test_queen_sprite_has_a_crown_and_fuzzy_pixels(self):
        pixels = {pixel for row in BEE_SPRITE for pixel in row}

        self.assertIn("P", pixels)
        self.assertIn("G", pixels)
        self.assertIn("T", pixels)
        self.assertEqual(len(BEE_SPRITE), 16)
        self.assertTrue(all(len(row) == 16 for row in BEE_SPRITE))

    def test_three_facing_frames_are_cached_and_distinct(self):
        self.assertEqual(set(BEE_DIRECTION_SPRITES), set(BEE_DIRECTION_NAMES))
        self.assertEqual(
            len({tuple(sprite) for sprite in BEE_DIRECTION_SPRITES.values()}),
            3,
        )
        self.assertEqual(
            set(BEE_DIRECTION_IMAGES),
            {(direction, wing) for direction in BEE_DIRECTION_NAMES for wing in (0, 1)},
        )
        self.assertTrue(
            all(
                not BEE_DIRECTION_IMAGES[(direction, 0)].isNull()
                and not BEE_DIRECTION_IMAGES[(direction, 1)].isNull()
                and BEE_DIRECTION_IMAGES[(direction, 0)] != BEE_DIRECTION_IMAGES[(direction, 1)]
                for direction in BEE_DIRECTION_NAMES
            )
        )

    def test_screen_vectors_select_left_front_or_right(self):
        cases = (
            ((1, 0), "right"),
            ((1, 1), "right"),
            ((0, 1), "front"),
            ((-1, 1), "left"),
            ((-1, 0), "left"),
            ((-1, -1), "left"),
            ((0, -1), "front"),
            ((1, -1), "right"),
            ((0, 0), "front"),
        )
        for vector, direction in cases:
            with self.subTest(vector=vector):
                self.assertEqual(_direction_from_vector(*vector), direction)

    def test_hive_dock_has_the_requested_pixel_ui_actions(self):
        labels = tuple(label for _rect, label, _active in HiveDockWidget.action_buttons())

        self.assertEqual(labels, ("Chat", "Panel", "Notes", "Code", "Audio", "Link"))
        self.assertEqual(BEE_PIXEL_SIZE, 4)

    def test_settings_and_connections_do_not_open_the_panel(self):
        opened = []
        dashboard = SimpleNamespace(
            open_audio_settings=lambda: opened.append("settings"),
            open_phone_companion=lambda: opened.append("connections"),
        )
        robot = SimpleNamespace(
            dashboard=dashboard,
            show_companion=lambda _page: opened.append("panel"),
        )

        RobotWidget.open_dashboard_audio_settings(robot)
        RobotWidget.open_dashboard_phone_companion(robot)

        self.assertEqual(opened, ["settings", "connections"])


if __name__ == "__main__":
    unittest.main()
