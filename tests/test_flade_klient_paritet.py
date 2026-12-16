"""Desk og mobil har samme flade-kontrakt; kun intentlageret er platformens."""
import re
from pathlib import Path

ROD = Path(__file__).resolve().parents[1] / 'apps'


def _kontrakt(app):
    tekst = (ROD / app / 'src/lib/fladeHandling.ts').read_text(encoding='utf-8')
    tekst = re.sub(r"^import .* from 'expo-[a-z-]+'\n", '', tekst, flags=re.M)
    tekst = re.sub(r'// <intentlager>.*?// </intentlager>', '', tekst, flags=re.S)
    return [linje for linje in tekst.splitlines() if linje]


def test_desk_and_mobile_share_one_client_contract():
    assert _kontrakt('jarvis-desk') == _kontrakt('mobile')
