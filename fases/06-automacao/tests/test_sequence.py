from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[3]


class ComposeSequenceTests(unittest.TestCase):
    def test_phase02_uses_phase01_project_for_integrated_files(self):
        phase02 = (ROOT / "fases/02-rede-dns/lab").read_text()
        self.assertIn('"infralab-fase01"', phase02)
        self.assertIn('../01-linux-docker/compose.yaml', phase02)
        self.assertIn('"dns.yaml"', phase02)
        self.assertIn('"up", "-d", "--wait"', phase02)

    def test_coordinator_does_not_apply_base_compose_after_dns_overlay(self):
        bash = (ROOT / "fases/06-automacao/lab").read_text()
        ps = (ROOT / "fases/06-automacao/lab.ps1").read_text()
        self.assertRegex(bash, r'start_all\(\) \{ phase02; phase03; phase04; health; \}')
        self.assertNotIn('phase01()', bash)
        self.assertIn("Invoke-Phase 'fases/02-rede-dns' @('up')", ps)
        start = ps.split("function Start-All", 1)[1].split("function Stop-All", 1)[0]
        self.assertNotIn("01-linux-docker", start)

    def test_dependencies_and_shutdown_order_are_consistent(self):
        bash = (ROOT / "fases/06-automacao/lab").read_text()
        ps = (ROOT / "fases/06-automacao/lab.ps1").read_text()
        start = bash.split("start_all() {", 1)[1].split("\n", 1)[0]
        self.assertLess(start.index("phase02"), start.index("phase03"))
        self.assertLess(start.index("phase03"), start.index("phase04"))
        self.assertLess(ps.index("fases/02-rede-dns' @('up')"), ps.index("fases/03-monitoramento' @('up')"))
        self.assertLess(ps.index("fases/03-monitoramento' @('up')"), ps.index("fases/04-glpi' @('up')"))
        stop = ps.split("function Stop-All", 1)[1].split("function Report", 1)[0]
        self.assertLess(stop.index("@('bridge-stop')"), stop.index("@('stop')"))
        self.assertLess(stop.index("fases/03-monitoramento"), stop.index("fases/02-rede-dns"))


if __name__ == "__main__":
    unittest.main()
