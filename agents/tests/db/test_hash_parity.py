"""public.compute_package_sha256() must equal the TypeScript packageSha256() (apps/web/tests/hash.test.ts) for identical inputs."""

import hashlib


def test_sql_package_hash_matches_reference(db):
    cv, ans, snap = "a" * 64, "b" * 64, "c" * 64
    expected = hashlib.sha256(f"{cv}.{ans}.{snap}.1.".encode()).hexdigest()
    got = db.execute(
        "select public.compute_package_sha256(%s,%s,%s,1,null)", (cv, ans, snap)
    ).fetchone()[0]
    assert got == expected
    assert got == "890a797ea015971e546aa1658bbd59d06b9fd863a648345dc1faa5cabd81c009"
