// NILTV web — environment config.
// Dev stack (niltv-dev). Must be the CloudFront domain: the API only answers
// through CloudFront.
window.NILTV_CONFIG = {
  apiBase: "https://d1nm1d2txb83wa.cloudfront.net",
  // Lambda function URL for /payouts/start (niltv-payouts-start, us-east-1).
  // Empty until the function URL is created; the page shows "not live yet".
  payoutsApi: "https://7xmxwsdz6jjxdnnp32yyepu4ui0faomc.lambda-url.us-east-1.on.aws/",
  // Athlete signup intake: the dashboard API's public POST /api/applications/
  // (niltv-dashboard, applications router; CORS allows this origin). Empty =
  // the /athlete-signup/ form runs in demo mode and shows the payload instead.
  applicationsApi: "https://api-dev.niltv.com/api/applications/",
  // Athlete Content Hub API base, with a trailing slash. Empty = /hub/ runs
  // on sample data (hub/sample-asks.json) and says so on the page.
  hubApi: "",
  // Community Star intake: the dashboard API's public POST
  // /api/community-star/applications (one entry per email, 409 on a repeat,
  // 410 outside Nov 2 - Nov 23). Empty = the /communitystar/ form runs in
  // demo mode and shows the payload instead.
  communityStarApi: "https://api-dev.niltv.com/api/community-star/applications",
  // Community Star "Get notified" signups before Nov 2 (POST, public; same
  // export as the applications). Empty = the signup runs in demo mode.
  communityStarNotifyApi: "",
  // Cloudflare Turnstile site key for Community Star votes (public by design).
  // Empty = no widget, and the API then decides: dev skips the check, prod
  // refuses votes until its secret is set. Once the API has a secret and this
  // is still empty, the page holds voting as paused. Ship both together, see
  // "Community Star voting" in DEVELOPING.md.
  communityStarTurnstileSiteKey: "",
  // NIL TV Portal for this stage. Older portal invite links
  // (?account=create&next=portal) forward to its Create account form. deploy.ps1 -Env prod writes the
  // prod portal instead.
  portalUrl: "https://portal-dev.niltv.com",
  cognito: {
    // niltv-dev pool + the niltv-dev-web client (SRP, no secret - browser
    // safe). deploy.ps1 -Env prod writes the prod pool and client instead.
    userPoolId: "us-east-1_fxm8vObBQ",
    clientId: "69hvk5aatjjcsij0ian5n72n23",
  },
};
