import subprocess
import unittest
from unittest.mock import Mock, call

from publish_image import publish

IMAGE = "ghcr.io/example/practice:1.0.0"
PUSH = call("push", IMAGE)
PULL = call("pull", IMAGE)


def failure(message):
    return subprocess.CalledProcessError(1, "docker", output=message)


class TestImagePublication(unittest.TestCase):
    def test_retry_starts_with_pull(self):
        run = Mock(
            side_effect=[
                "saved",
                failure(f"{IMAGE}: not found"),
                failure("denied"),
                failure("manifest unknown"),
                "pushed",
                "pulled",
                "saved",
            ]
        )
        pause = Mock()
        publish(IMAGE, run, pause)
        pause.assert_called_once_with(10)
        self.assertEqual(run.call_args_list[1:-1], [PULL, PUSH, PULL, PUSH, PULL])

    def test_existing_image_is_only_checked(self):
        run = Mock(side_effect=["saved", "pulled", "saved"])
        publish(IMAGE, run, Mock())
        self.assertNotIn(PUSH, run.call_args_list)

    def test_lost_push_response_does_not_repeat_push(self):
        run = Mock(
            side_effect=[
                "saved",
                failure(f"{IMAGE}: not found"),
                failure("connection lost"),
                "pulled",
                "saved",
            ]
        )
        publish(IMAGE, run, Mock())
        self.assertEqual(run.call_args_list[1:-1], [PULL, PUSH, PULL])

    def test_conflict_stops_immediately(self):
        run = Mock(side_effect=["saved", "pulled", "different"])
        with self.assertRaises(ValueError):
            publish(IMAGE, run, Mock())
        self.assertNotIn(PUSH, run.call_args_list)

    def test_unknown_pull_error_never_pushes(self):
        run = Mock(side_effect=["saved"] + [failure("connection lost")] * 3)
        with self.assertRaises(SystemExit):
            publish(IMAGE, run, Mock())
        self.assertEqual(run.call_args_list[1:], [PULL] * 3)
