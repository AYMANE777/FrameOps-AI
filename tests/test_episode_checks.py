from scripts.review_sandlight import validate_decode
import unittest


class EpisodeChecks(unittest.TestCase):
    log = "Video: h264, 1080x1920, 30 fps\nAudio: aac, 48000 Hz\nframe= 123\nframe= 450"

    def test_final_count(self):
        self.assertEqual(validate_decode(self.log, [1]*15), 450)

    def test_truncated_or_wrong_format(self):
        for key in ['450', '48000', '1080x1920', '30 fps', 'h264', 'aac']:
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate_decode(self.log.replace(key, '0'), [1]*15)

    def test_missing_shot(self):
        with self.assertRaises(ValueError):
            validate_decode(self.log, [1]*13+[2])

    def test_review_rejects_ambiguous_answer(self):
        from scripts.inspect_sandlight import flagged_frames
        rows = [{'passed': False}, {'clipped_text': 'false', 'corruption': False},
                {'clipped_text': False, 'corruption': False}]
        self.assertEqual(flagged_frames(rows, 3), [0, 1])
        with self.assertRaises(ValueError):
            flagged_frames(rows, 4)

    def test_empty_captions(self):
        import tempfile
        from pathlib import Path
        from scripts.review_sandlight import caption_boxes
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            (folder / 'titles.ass').write_text('[Events]')
            with self.assertRaises(ValueError):
                caption_boxes(folder)
