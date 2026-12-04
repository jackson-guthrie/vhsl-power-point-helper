/* Where the page reads its data.
 *
 * Fill these in from the Supabase project (Settings -> API). The anon key is designed to be
 * public: it is shipped to every browser, and row level security is what stops it reading or
 * writing anything except the two read-only views. The service role key must never appear
 * here or anywhere else in this repo.
 *
 * Left empty, the page falls back to the JSON in site/data/, which is what `make serve` builds
 * locally.
 */
window.VHSL_SUPABASE = {
  url: "",
  anonKey: "",
};
