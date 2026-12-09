import json
import unittest
from camping_index import rows, star_value


class CampingIndexTests(unittest.TestCase):
    def test_strict_star_labels_not_ordinal_category(self):
        for label, n in {"3 estrelles":3,"4 estrellas":4,"CINCO ESTRELLAS":5,
                         "Primera":None,"4.9 opiniones":None,"S":None}.items():
            self.assertEqual(star_value(label), n)

    def test_basque_registry_preserves_its_categories(self):
        raw = json.dumps([
            {"lodgingType":"Campings", "signatura":"TEST", "documentName":"Test camping",
             "municipality":"A", "territory":"Bizkaia", "category":"P"},
            {"lodgingType":"Otra", "signatura":"OTHER", "documentName":"Test camping",
             "municipality":"A", "territory":"Bizkaia", "category":"P"}
        ]).encode()
        entries = list(rows(raw, "Euskadi"))
        self.assertEqual(len(entries),1)
        self.assertEqual(entries[0][-1],"Primera")
        self.assertIsNone(star_value(entries[0][-1]))
