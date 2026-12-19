// The page /offline: lists the plans kept offline (from localStorage, see plan_offline.js) and
// tries the network again on request. A file of its own: the content security policy forbids
// inline scripts. The service worker keeps it together with the page.
"use strict";

const OFFLINE_PLANS_KEY = "move.offline.plans";

function keptPlans() {
  try {
    return JSON.parse(localStorage.getItem(OFFLINE_PLANS_KEY)) || [];
  } catch (error) {
    console.error(error);
    return [];
  }
}

function planItem(plan) {
  const item = document.createElement("li");
  const link = document.createElement("a");
  link.href = `/plans/${encodeURIComponent(plan.id)}`;
  link.textContent = plan.name;
  const when = document.createElement("span");
  when.className = "muted";
  when.textContent = ` · bewaard ${plan.savedAt}`;
  item.append(link, when);
  return item;
}

function listOfflinePlans() {
  const plans = keptPlans();
  const list = document.getElementById("offline-plans");
  for (const plan of plans) {
    list.appendChild(planItem(plan));
  }
  document.getElementById("no-plans").hidden = plans.length > 0;
}

listOfflinePlans();
document.getElementById("retry").addEventListener("click", () => location.reload());
