/* Where the page reads its data.
 *
 * The publishable (anon) key is designed to be public: it ships to every browser, and row
 * level security is what stops it reading or writing anything except the two read-only views.
 * The secret (service_role) key must never appear here — the nightly workflow reads it from
 * GitHub Actions secrets, and tests/test_config.py fails if one is ever committed.
 *
 * Left empty, the page falls back to the JSON in site/data/, which is what `make serve` builds
 * locally.
 */
window.VHSL_SUPABASE = {
  url: "",
  anonKey: "sb_publishable_iad8GuOfUkvlgDAo5NPvJg_oJFshTuN",
};
