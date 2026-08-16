import subprocess
import unittest

from sdbackup.system.power import PowerController


class PowerControllerTests(unittest.TestCase):
    def test_syncs_before_poweroff(self) -> None:
        commands = []

        def runner(command):
            commands.append(tuple(command))
            return subprocess.CompletedProcess(command, 0, "", "")

        PowerController(runner).power_off()
        self.assertEqual(commands, [("sync",), ("systemctl", "poweroff")])


if __name__ == "__main__":
    unittest.main()
