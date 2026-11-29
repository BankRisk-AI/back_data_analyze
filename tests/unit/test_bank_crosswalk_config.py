"""config/bank_crosswalk.yaml: shape, no LEI in two groups, the CW-2 decisions."""
from pathlib import Path

import yaml

from app.core.panel_reader import approved_crosswalks

ROOT = Path(__file__).resolve().parents[2]
GROUPS = yaml.safe_load((ROOT / "config" / "bank_crosswalk.yaml").read_text(encoding="utf-8"))["crosswalks"]


def test_every_group_has_status_members_reason_and_evidence():
    for g in GROUPS:
        assert g["status"] in {"approved", "proposed"}, g["group_id"]
        assert len(g["members"]) >= 2 and g["reason"] and g["evidence"], g["group_id"]
        assert g["decided_by"] == "owner" and g["decided_on"], g["group_id"]


def test_an_lei_is_in_one_group_only_and_looks_like_an_lei():
    leis = [m["lei"] for g in GROUPS for m in g["members"]]
    assert all(isinstance(lei, str) and len(lei) == 20 for lei in leis)
    assert len(leis) == len(set(leis))


def test_cw2_decisions():
    approved = {g["group_id"]: [m["lei"] for m in g["members"]] for g in GROUPS if g["status"] == "approved"}
    assert len(approved) == 24 and not [g for g in GROUPS if g["status"] != "approved"]
    assert len(approved["sns_volksholding_volksbank"]) == 3
    assert approved["abanca_holding_to_corporacion"][0] == "95980020140005986047"
    for group in ("bfa_tenedora", "hsh_hamburg_commercial_bank", "volksbank_wien", "novo_banco_to_lsf_nani",
                  "nova_kbm_to_biser_topco", "nordea_group_to_abp", "abn_amro_group_to_bank", "promontoria_to_bawag"):
        assert group in approved
    rejected = {"529900JP9C734S1LE008", "9ZHRYM6F437SQJ6OUG95",            # Raiffeisen Landesbanken-Holding / RBI
                "529900USFSZYPS075O24", "529900GJD3OQLRZCKW37", "529900SSGT49ZZSWYE62"}   # Volkswagen entities
    assert not rejected & set(approved_crosswalks(ROOT / "config"))
