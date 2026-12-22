"""Laas paa tvaers af processer: kun én bygger, den anden genbruger resultatet."""
from __future__ import annotations

import threading
import time

from core.runtime.process_lock import exclusive_file_lock, run_exclusive_rebuild


def test_to_aabne_filer_udelukker_hinanden(tmp_path):
    lock = tmp_path / "l.lock"
    haendelser = []

    def a():
        with exclusive_file_lock(lock):
            haendelser.append("a ind")
            time.sleep(0.3)
            haendelser.append("a ud")

    def b():
        time.sleep(0.1)  # a har laasen
        with exclusive_file_lock(lock):
            haendelser.append("b ind")

    ta, tb = threading.Thread(target=a), threading.Thread(target=b)
    ta.start(); tb.start(); ta.join(); tb.join()
    assert haendelser == ["a ind", "a ud", "b ind"]


def test_bygger_ikke_hvis_en_anden_proces_leverede_mens_vi_ventede(tmp_path):
    lock, artefakt = tmp_path / "l.lock", tmp_path / "indeks.pkl"
    bygget = []
    resultat = {}

    def anden_proces():
        with exclusive_file_lock(lock):
            time.sleep(0.3)
            artefakt.write_text("faerdig")  # skrives MENS den vi tester venter

    t = threading.Thread(target=anden_proces)
    t.start()
    time.sleep(0.1)
    resultat["ramt"] = run_exclusive_rebuild(lock, artefakt, lambda: bygget.append(1))
    t.join()
    assert resultat["ramt"] is False and bygget == []


def test_bygger_naar_artefaktet_mangler_eller_er_aeldre(tmp_path):
    lock, artefakt = tmp_path / "l.lock", tmp_path / "indeks.pkl"
    bygget = []
    assert run_exclusive_rebuild(lock, artefakt, lambda: bygget.append("ny")) is True     # findes ikke
    artefakt.write_text("gammel")
    time.sleep(0.05)
    assert run_exclusive_rebuild(lock, artefakt, lambda: bygget.append("foraeldet")) is True  # aeldre end ventetiden
    assert bygget == ["ny", "foraeldet"]
