"""The CPU limit is read from the cgroup file, not from os.cpu_count()."""

from pathlib import Path

import pytest

from app.cpu import cgroup_cpu_limit, usable_cpus


def cpu_max_file(tmp_path: Path, content: str) -> Path:
    path = tmp_path / "cpu.max"
    path.write_text(content)
    return path


@pytest.mark.parametrize(
    ("content", "limit"),
    [("200000 100000\n", 2.0), ("150000 100000\n", 1.5), ("max 100000\n", None)],
)
def test_reads_the_limit_in_cores(tmp_path: Path, content: str, limit: float | None) -> None:
    assert cgroup_cpu_limit(cpu_max_file(tmp_path, content)) == limit


def test_no_cgroup_file_means_no_limit(tmp_path: Path) -> None:
    assert cgroup_cpu_limit(tmp_path / "missing") is None


def test_a_two_cpu_limit_gives_two_even_on_a_bigger_machine(tmp_path: Path) -> None:
    assert usable_cpus(cpu_max_file(tmp_path, "200000 100000")) == 2


def test_a_fractional_limit_rounds_down_but_never_below_one(tmp_path: Path) -> None:
    assert usable_cpus(cpu_max_file(tmp_path, "150000 100000")) == 1
    assert usable_cpus(cpu_max_file(tmp_path, "50000 100000")) == 1
