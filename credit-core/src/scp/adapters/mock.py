import hashlib

from scp.adapters.base import BureauAdapter, TaxAdapter


def bin_hash(bin_iin):
    return int(hashlib.sha256(bin_iin.encode()).hexdigest(), 16)


class MockBureau(BureauAdapter):
    PRESETS = {
        "111": (790, 0),
        "555": (600, 1),
        "777": (520, 2),
        "999": (480, 3),
    }

    def fetch(self, bin_iin):
        for prefix, (score, delinquencies) in self.PRESETS.items():
            if bin_iin.startswith(prefix):
                return {"score": score, "delinquencies_12m": delinquencies, "source": "mock-bureau"}
        h = bin_hash(bin_iin)
        delinquencies = (h // 7) % 3 if h % 5 == 0 else 0
        return {"score": 560 + h % 220, "delinquencies_12m": delinquencies, "source": "mock-bureau"}


class MockTax(TaxAdapter):
    def fetch(self, bin_iin):
        return {"tax_arrears": bin_iin.startswith("888"), "source": "mock-tax"}
