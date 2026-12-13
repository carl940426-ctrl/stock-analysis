export default {
  async scheduled(event, env) {
    if (!env.LINE_CRON_SECRET || env.LINE_CRON_SECRET.length < 32) throw Error("missing secret");
    const response = await fetch("https://morning-desk-iota.vercel.app/api/line_daily", {
      method: "POST", redirect: "error",
      headers: { Authorization: "Bearer " + env.LINE_CRON_SECRET }
    });
    if (!response.ok) throw Error("Morning push check failed: " + response.status);
  }
};
