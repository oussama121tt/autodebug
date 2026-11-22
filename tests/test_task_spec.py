"""Spécification d'installation : install_config traduit en commandes (sans réseau ni Podman)."""

from __future__ import annotations

from autodebug.task_spec import install_commands, install_script


def test_requirements_puis_pip_packages_puis_install() -> None:
    spec = {
        "packages": "requirements.txt",
        "reqs_path": ["requirements.txt"],
        "pip_packages": ["pytest", "requests-mock"],
        "install": "pip install -e .",
    }
    cmds = install_commands(spec)
    assert cmds[0] == "python -m pip install -r requirements.txt"
    assert cmds[1] == "python -m pip install pytest requests-mock"
    assert cmds[2] == "pip install -e ."
    assert len(cmds) == 3


def test_liste_de_paquets_avec_versions_est_quotee() -> None:
    spec = {
        "packages": "numpy>=1.16.0 enum34 lz4 cryptography",
        "pip_packages": ["pytest"],
        "install": "pip install -e .[dev]",
    }
    cmds = install_commands(spec)
    assert cmds[0].startswith("python -m pip install ")
    assert "numpy>=1.16.0" in cmds[0] or "'numpy>=1.16.0'" in cmds[0]
    assert cmds[-1] == "pip install -e .[dev]"


def test_script_arrete_au_premier_echec() -> None:
    script = install_script({"install": "pip install -e ."}, log="/tmp/x.log")
    assert "|| exit 1" in script
    assert script.endswith("exit 0")


def test_requirements_ecrits_avant_installation() -> None:
    spec = {
        "packages": "requirements.txt",
        "reqs_path": ["requirements.txt"],
        "install": "pip install -e .",
    }
    script = install_script(spec, requirements="numpy==1.0\nrequests\n")
    assert "cat > requirements.txt <<'__AD_REQS__'" in script
    assert script.index("__AD_REQS__\n") < script.index("pip install -r")
    assert "numpy==1.0" in script


def test_setuptools_epingle_si_packaging_ancien() -> None:
    spec = {
        "packages": "requirements.txt",
        "reqs_path": ["requirements.txt"],
        "install": "pip install -e .",
    }
    ancien = install_script(spec, requirements="packaging==21.3\n")
    recent = install_script(spec, requirements="packaging==24.2\n")
    assert "setuptools<68" in ancien
    assert "setuptools<68" not in recent


def test_environment_yml_ignore_car_deja_dans_l_image() -> None:
    from autodebug.task_spec import install_commands

    spec = {
        "packages": "environment.yml",
        "pip_packages": ["pytest"],
        "install": "pip install -e .",
    }
    cmds = install_commands(spec)
    assert not any("environment.yml" in c for c in cmds)
    assert cmds[-1] == "pip install -e ."


def test_requirements_sans_reqs_path_ecrit_le_fichier_de_packages() -> None:
    from autodebug.task_spec import install_script

    spec = {"packages": "requirements.txt", "reqs_path": None, "install": "pip install -e ."}
    script = install_script(spec, "attrs==24.2.0")
    assert "cat > requirements.txt" in script
    assert script.index("cat > requirements.txt") < script.index("pip install -r requirements.txt")


def test_dossier_de_reqs_path_cree_avant_ecriture() -> None:
    from autodebug.task_spec import install_script

    spec = {"packages": "requirements.txt", "reqs_path": ["requirements/base.txt"], "install": "x"}
    script = install_script(spec, "attrs==24.2.0")
    assert script.index('mkdir -p "$(dirname requirements/base.txt)"') < script.index(
        "cat > requirements/base.txt"
    )


def test_entree_pip_packages_groupee_est_decoupee() -> None:
    from autodebug.task_spec import install_commands

    cmds = install_commands({"pip_packages": ["pytest pytest-xdist", "pytest"]})
    assert cmds == ["python -m pip install pytest pytest-xdist pytest"]
