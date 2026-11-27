from dataclasses import dataclass


class BureauAdapter:
    def fetch(self, bin_iin):
        raise NotImplementedError


class TaxAdapter:
    def fetch(self, bin_iin):
        raise NotImplementedError


@dataclass
class Adapters:
    bureau: BureauAdapter
    tax: TaxAdapter
