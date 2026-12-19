import copy
import unittest

from arc_compare_manifests import (
    SCHEMA_CATEGORIES, SECURITY_CATEGORIES, REFERENCE_TABLES, compare, digest, validate, unique_object,
)


def example():
    objects={k: [] for k in SCHEMA_CATEGORIES}
    objects["columns"]=[["accounts",1,"code","varchar",True]]
    schema={"format":"arc-public-structural-manifest-v1","postgres_major":17,
            "objects":objects}
    schema["sha256"]=digest(schema)
    schema["category_sha256"]={k:digest(v) for k,v in objects.items()}
    schema["counts"]={k:len(v) for k,v in objects.items()}
    tables={k:{"count":1,"sha256":digest([k])} for k in REFERENCE_TABLES}
    ref={"format":"arc-fixture-reference-values-v1","tables":tables}
    ref["sha256"]=digest(ref)
    return {"source_sha":"a"*40,"schema":schema,"reference_values":ref,
            "unified_reference_table_counts":{k:1 for k in tables},
            "unified_reference_candidate_rows":14,"unified_reference_synthetic_dependency_rows":1,
            "historical_schema_equivalence_verified":False,
            "reference_data_complete":False,"live_bootstrap_authorized":False}


def rehash_schema(m):
    s=m["schema"]
    s["sha256"]=digest({k:s[k] for k in ("format","postgres_major","objects")})
    s["category_sha256"]={k:digest(v) for k,v in s["objects"].items()}
    s["counts"]={k:len(v) for k,v in s["objects"].items()}


def rehash_reference(m):
    r=m["reference_values"]
    r["sha256"]=digest({"format":r["format"],"tables":r["tables"]})


def add_security(m):
    objects={k:[] for k in SECURITY_CATEGORIES}
    objects["relation_acl"]=[["accounts","r","owner","runtime","SELECT",False]]
    security={"format":"arc-fixture-security-manifest-v1","objects":objects}
    security["sha256"]=digest(security)
    security["counts"]={k:len(v) for k,v in objects.items()}
    security["category_sha256"]={k:digest(v) for k,v in objects.items()}
    m["security"]=security
    return m


class ManifestTests(unittest.TestCase):
    def test_security_scope_match(self):
        a=add_security(example())
        r=compare(a,copy.deepcopy(a))
        self.assertTrue(r["security_scope_compared"])
        self.assertTrue(r["matching_reviewed_scope"])
        self.assertFalse(r["effective_runtime_access_verified"])

    def test_security_scope_mismatch(self):
        with self.assertRaises(ValueError):
            compare(example(),add_security(example()))

    def test_security_acl_drift(self):
        a=add_security(example())
        b=copy.deepcopy(a)
        s=b["security"]
        s["objects"]["relation_acl"][0][-1]=True
        s["category_sha256"]={k:digest(v) for k,v in s["objects"].items()}
        s["sha256"]=digest({"format":s["format"],"objects":s["objects"]})
        r=compare(a,b)
        self.assertFalse(r["matching_reviewed_scope"])
        self.assertEqual(r["security_differences"]["relation_acl"],
                         {"before":1,"after":1,"removed_rows":1,"added_rows":1})

    def test_security_tamper(self):
        a=add_security(example())
        a["security"]["objects"]["relation_acl"][0][-1]=True
        with self.assertRaises(ValueError):
            validate(a)

    def test_legacy_scope_not_security_qualified(self):
        a=example()
        r=compare(a,a)
        self.assertFalse(r["security_scope_compared"])
        self.assertFalse(r["effective_runtime_access_verified"])

    def test_identical_scope_different_commit(self):
        a=example()
        b=copy.deepcopy(a)
        b["source_sha"]="b"*40
        r=compare(a,b)
        self.assertTrue(r["matching_reviewed_scope"])
        self.assertFalse(r["live_bootstrap_authorized"])
        self.assertFalse(r["reference_leaf_digests_independently_verified"])

    def test_same_count_structural_drift(self):
        a=example()
        b=copy.deepcopy(a)
        b["schema"]["objects"]["columns"][0][-1]=False
        rehash_schema(b)
        r=compare(a,b)
        self.assertFalse(r["matching_reviewed_scope"])
        self.assertEqual(r["structural_differences"]["columns"],
                         {"before":1,"after":1,"removed_rows":1,"added_rows":1})

    def test_same_count_reference_drift(self):
        a=example()
        b=copy.deepcopy(a)
        b["reference_values"]["tables"]["accounts"]["sha256"]=digest(["changed"])
        rehash_reference(b)
        r=compare(a,b)
        self.assertFalse(r["matching_reviewed_scope"])
        self.assertEqual(r["reference_differences"]["accounts"],
                         {"before":1,"after":1,"digest_changed":True})

    def test_composition_drift(self):
        a=example()
        b=copy.deepcopy(a)
        b["unified_reference_candidate_rows"]=13
        b["unified_reference_synthetic_dependency_rows"]=2
        self.assertFalse(compare(a,b)["matching_reviewed_scope"])

    def test_tampered_schema(self):
        a=example()
        a["schema"]["objects"]["columns"][0][-1]=False
        with self.assertRaises(ValueError):
            validate(a)

    def test_tampered_reference(self):
        a=example()
        a["reference_values"]["tables"]["accounts"]["sha256"]="f"*64
        with self.assertRaises(ValueError):
            validate(a)

    def test_incomplete_inventory(self):
        a=example()
        del a["schema"]["objects"]["views"]
        rehash_schema(a)
        with self.assertRaises(ValueError):
            validate(a)

    def test_version_mismatch(self):
        a=example()
        b=copy.deepcopy(a)
        b["schema"]["postgres_major"]=18
        rehash_schema(b)
        with self.assertRaises(ValueError):
            compare(a,b)

    def test_no_release_assertion(self):
        a=example()
        a["live_bootstrap_authorized"]=True
        with self.assertRaises(ValueError):
            validate(a)

    def test_duplicate_json_key(self):
        with self.assertRaises(ValueError):
            unique_object([("schema",{}),("schema",{})])

    def test_reference_total_mismatch(self):
        a=example()
        a["unified_reference_candidate_rows"]=99
        with self.assertRaises(ValueError):
            validate(a)


if __name__ == "__main__":
    unittest.main()
