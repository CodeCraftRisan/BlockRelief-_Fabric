const root = document.querySelector("#root");
const profiles = {
  Admin: [
    "AR",
    "Arif Rahman",
    "Register households, finalize budgets and release payments.",
  ],
  Donor: [
    "NB",
    "Nadia Bashir",
    "Choose a campaign and follow a simulated donation.",
  ],
  Volunteer: [
    "SH",
    "Sami Haque",
    "Submit fictional household reports and track review.",
  ],
  NGO: ["TM", "Tania Mir", "Review allocations and cast the NGO vote."],
  Bank: ["RK", "Rafi Khan", "Check funding and cast an independent bank vote."],
};
const roster = [
  ["SYLHET", "Sylhet", 24.895, 91.87],
  ["KURIGRAM", "Kurigram", 25.81, 89.65],
  ["SUNAMGANJ", "Sunamganj", 25.065, 91.4],
  ["NETROKONA", "Netrokona", 24.88, 90.73],
  ["FENI", "Feni", 23.01, 91.4],
].map(([ID, Name, Lat, Lon]) => ({ ID, Name, Lat, Lon }));
const paths = {
  map: "M3 5l6-2 6 2 6-2v16l-6 2-6-2-6 2z M9 3v16 M15 5v16",
  homes: "M3 11l9-8 9 8M5 10v11h14V10M10 21v-7h4v7",
  votes: "M4 3h16v18H4z M8 12l3 3 5-6",
  ledger: "M12 2l10 5-10 5L2 7z M2 12l10 5 10-5 M2 17l10 5 10-5",
  donor: "M12 21L4 13C-3 5 7 0 12 7 17 0 27 5 20 13Z",
  arrow: "M4 12h16m-6-6 6 6-6 6",
  exit: "M10 4H4v16h6M9 12h12l-4-4m4 4-4 4",
  export: "M4 15v5h16v-5M12 3v13l-5-5m5 5 5-5",
  check: "M4 12l5 5L20 6",
};
const icon = (id) =>
  `<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="${paths[id]}"/></svg>`;
const brand = `<div class="brand"><i>${icon("ledger")}</i>BlockRelief</div>`;
const esc = (x) =>
  String(x)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
const btn = (action, label, id = "", cls = "") =>
  `<button type="button" data-action="${action}" data-id="${esc(id)}" class="${cls}">${label}</button>`;
const fmt = (n) =>
  "৳" + n.toLocaleString("en-US", { maximumFractionDigits: 2 });
const badge = (t, tone = "") => `<span class="badge ${tone}">${t}</span>`;
const pages = {
  map: "Overview",
  donor: "Donations",
  homes: "Households",
  votes: "Approvals",
  ledger: "Explorer",
};
const starting = {
  Admin: "map",
  Donor: "donor",
  Volunteer: "homes",
  NGO: "votes",
  Bank: "votes",
};
let session = sessionStorage.getItem("br-session") || "",
  state,
  selected = "SYLHET",
  page = "map",
  message = "",
  error = "",
  search = "",
  scope = "",
  outline = "",
  busy = false;
const region = (id = selected) => state.Regions.find((c) => c.ID === id);
const sum = (key) => state.Regions.reduce((a, c) => a + c[key], 0);
const project = ([x, y]) =>
  [(x - 87.65) * 61, (26.95 - y) * 66].map((n) => +n.toFixed(2));
const notice = () =>
  error
    ? `<p role="alert" class="alert">${esc(error)} ${btn("refresh", "Refresh", "", "link")}</p>`
    : message
      ? `<p role="status" class="notice">${icon("check")} ${esc(message)}</p>`
      : "";
async function boundary() {
  const geo = await (await fetch("/bangladesh.json")).json();
  outline = geo.features[0].geometry.coordinates
    .flatMap((poly) =>
      poly.map((ring) => "M" + ring.map(project).join("L") + "Z"),
    )
    .join("");
}
function map(landing = false) {
  return `<svg viewBox="0 0 348 438" class="country" aria-label="Bangladesh relief locations">
 <path d="${outline}" fill-rule="evenodd" class="land"/>
 ${(state?.Regions || roster)
   .map((r, i) => {
     const [x, y] = project([r.Lon, r.Lat]),
       is = r.ID === selected;
     return `<g transform="translate(${x} ${y})" class="pin ${is ? "selected" : ""}" ${landing ? "" : `tabindex="0" role="button" data-action="region" data-id="${r.ID}" aria-label="Map: ${r.Name}" aria-pressed="${is}"`}>
 <title>${r.Name}</title><circle r="${is ? 15 : 11}" opacity=".22"/><circle r="9"/><text y="3" text-anchor="middle">${i + 1}</text></g>`;
   })
   .join("")}</svg>`;
}
function welcome() {
  root.innerHTML = `<main class="welcome"><div class="poster">${brand}<div class="intro"><small>FLOOD RESPONSE / BANGLADESH</small><h1>Follow the funds.<br><em>See who signs.</em></h1><p>Explore five regional campaigns from the first donation to the final household payment.</p></div>
 <div class="introMap">${map(true)}<div class="mapkey">${roster.map((s, i) => `<span><b>0${i + 1}</b> ${s.Name}</span>`).join("")}</div></div>
 </div><section class="profiles"><div class="box">${badge("Interactive demo")}<h2>Choose your role</h2><p>Switch between accounts in one private demo session. No sign-up required.</p>${notice()}
 ${Object.entries(profiles)
   .map(([role, [initial, name, task]]) =>
     btn(
       "start",
       `<i>${initial}</i><span><strong>${role}</strong> · ${name}<sub>${task}</sub></span>${icon("arrow")}`,
       role,
       "account",
     ),
   )
   .join("")}
 <footer>Go chaincode on a simulated Fabric ledger. Fictional records, identities and payments. Sessions last up to one hour.</footer></div></section></main>`;
}
function metrics() {
  const cards = [
    [
      "Funds raised",
      fmt(sum("Raised")),
      Math.round((sum("Raised") / sum("Goal")) * 100) +
        "% of " +
        fmt(sum("Goal")),
    ],
    [
      "Households",
      sum("Count"),
      state.Reports.filter((x) => x.Status === "Pending").length +
        " reports pending",
    ],
    [
      "Paid out",
      fmt(sum("Paid")),
      state.Homes.filter((v) => v.paid).length + " households paid",
    ],
    [
      "Awaiting votes",
      state.Proposals.filter((x) => x.status === "PENDING").length,
      "Two organizations required",
    ],
  ];
  return `<div class="metrics">${cards.map(([k, v, s]) => `<article><span>${k}</span><strong>${v}</strong><sub>${s}</sub></article>`).join("")}</div>`;
}
function stage(r) {
  return r.Final
    ? state.Homes.filter((v) => v.regionID === r.ID).every((v) => v.paid)
      ? "Completed"
      : "In distribution"
    : r.Raised === r.Goal
      ? "Funded"
      : "Collecting";
}
function picker() {
  return `<select aria-label="Campaign" id="region">${state.Regions.map((r) => `<option ${r.ID === selected ? "selected" : ""} value="${r.ID}">${r.Name}</option>`).join("")}</select>`;
}
function summary() {
  const c = region();
  return `<div class="row"><h2>${c.Name}</h2>${badge(stage(c))}</div><div class="row"><b>${fmt(c.Raised)} raised</b><span>of ${fmt(c.Goal)}</span></div>
 <progress aria-label="Funding" max="${c.Goal}" value="${c.Raised}"></progress>
 <div class="row"><span>${c.Count} households</span><span>${fmt(c.Goal - c.Raised)} remaining</span></div>
 ${c.Final ? `<div class="row"><span>Reserve ${fmt(c.Reserve)}</span><span>Paid ${fmt(c.Paid)}</span></div>` : ""}`;
}
function overview() {
  return `<div class="mapgrid"><div class="panel map"><small>RESPONSE MAP · BD</small>${map()}<span>Choose a numbered marker</span></div>
 <article class="panel"><div class="row"><h2>Campaigns</h2>${badge("5 regions")}</div>${state.Regions.map((r, i) => btn("region", `<i>${i + 1}</i><b>${r.Name}</b><progress aria-label="${r.Name} raised" value="${r.Raised}" max="${r.Goal}"></progress><b>${Math.round((r.Raised / r.Goal) * 100)}%</b>`, r.ID, "campaign " + (r.ID === selected ? "active" : ""))).join("")}
 <div class="summary">${summary()}<div class="actions">${btn("page", "View donations", "donor", "secondary")}${btn("page", "View households", "homes", "primary")}${state.Role === "Admin" && !region().Final && region().Raised === region().Goal ? btn("finalize", "Finalize region", "", "primary") : ""}</div></div></article></div>
 <div class="row"><h2>Recent activity</h2>${btn("page", "Open explorer " + icon("arrow"), "ledger", "link")}</div>${entries([...state.Log].reverse().slice(0, 4))}`;
}
function donations() {
  const c = region(),
    gap = c.Goal - c.Raised;
  const records = state.Log.filter(
    (e) => e.Region === selected && e.Action === "DonationRecorded",
  ).reverse();
  return `<article class="panel"><div class="row"><small>REGIONAL FUND</small>${picker()}</div>${summary()}
 ${!gap ? "<p>Funding target met. Donations are closed for this campaign.</p>" : state.Role === "Donor" ? `<form data-form="donate"><label>Simulated amount (BDT)<input required name="Amount" type="number" min="1" max="${gap}" step="1" value="${Math.min(5000, gap)}"></label><button class="primary">Simulate donation ${icon("arrow")}</button></form><p>No payment details required. This action records a fictional donation only.</p>` : btn("switch", "Switch to Donor", "Donor", "primary")}</article>
 <div class="row"><h2>Donation receipts</h2>${btn("gifts", icon("export") + " Export CSV", "", "secondary")}</div>${entries(records)}`;
}
function reports() {
  const c = region(),
    admin = state.Role === "Admin";
  const pending = state.Reports.filter((p) => p.Region === selected);
  return `<article class="panel"><div class="row"><h2>Field intake</h2>${picker()}</div>
 ${c.Final ? "<p>Allocations finalized. Intake is closed for this region.</p>" : state.Role === "Volunteer" ? `<p>Submit a synthetic household for admin review. The demo uses fixed weights of 1, 2 and 3.</p><form data-form="report"><label>Priority<select name="Priority"><option>Standard</option><option>Elevated</option><option>Urgent</option></select></label><button class="primary">Submit report</button></form>` : admin ? `<p>Review incoming reports before finalizing. Registration recalculates the region’s allocations.</p>${c.Raised === c.Goal ? btn("finalize", "Finalize region", "", "primary") : ""}` : btn("switch", "Switch to Volunteer", "Volunteer", "secondary")}
 ${pending.map((p) => `<div class="item"><div><b>${p.ID}</b><sub>${p.Priority} priority</sub></div>${badge(p.Status)}${admin && p.Status === "Pending" ? `<div class="actions">${btn("dismiss", "Dismiss", p.ID)}${btn("accept", "Register household", p.ID, "primary")}</div>` : ""}</div>`).join("")}
 </article><h2>${c.Name} households</h2><p>90% of the target is allocated by relative weight. The remainder is reserved at finalization.</p><article class="panel">
 ${state.Homes.filter((v) => v.regionID === selected)
   .map((v) => {
     const proposal = state.Proposals.find(
       (p) => p.victimID === v.victimID && p.status !== "REJECTED",
     );
     return `<div class="item"><div><b>${v.name}</b><sub>Weight ${v.score}</sub></div><strong>${fmt(v.allocatedAmountBDT)}</strong>${v.paid ? badge("Paid") : proposal ? btn("page", "See proposal", "votes", "secondary") : c.Final && admin ? btn("propose", "Propose payment", v.victimID, "primary") : badge(c.Final ? "Ready" : "Allocated", "neutral")}</div>`;
   })
   .join("")}</article>`;
}
function votes() {
  const role = state.Role,
    org = role === "NGO" ? "Org2MSP" : "Org3MSP";
  return `<p>NGO and Bank must each approve a proposal before Admin can release the simulated payment. Rejection closes a proposal.</p>${[
    ...state.Proposals,
  ]
    .reverse()
    .map((p) => {
      const vote =
        ["NGO", "Bank"].includes(role) &&
        !p.approvals[org] &&
        p.status === "PENDING";
      const active = p.status === "PENDING";
      return `<article class="panel"><div class="row"><h2>${p.victimID} · ${region(p.regionID).Name}</h2>${badge(p.status, p.status === "REJECTED" ? "warn" : "")}</div>
 <div class="row"><span class="mono">${p.proposalID}</span><strong>${fmt(p.amountBDT)}</strong></div>
 <div class="actions">${["NGO", "Bank"].map((n, i) => badge(n + " · " + (p.approvals["Org" + (i + 2) + "MSP"] ? "Approved" : active ? "Waiting" : "Closed"), p.approvals["Org" + (i + 2) + "MSP"] ? "" : "neutral")).join("")}<b>${p.approvalCount} / 2</b></div>
 <div class="actions">${vote ? btn("approve", "Approve", p.proposalID, "primary") + btn("reject", "Reject", p.proposalID, "danger") : active ? btn("switch", "Switch to " + (!p.approvals.Org2MSP ? "NGO" : "Bank"), !p.approvals.Org2MSP ? "NGO" : "Bank", "primary") : p.status === "APPROVED" ? (role === "Admin" ? btn("execute", "Release payment", p.proposalID, "primary") : btn("switch", "Switch to Admin", "Admin", "primary")) : p.status === "EXECUTED" ? btn("details", "View receipt", state.Log.find((e) => e.Ref === p.proposalID && e.Action === "PaymentExecuted").ID, "secondary") : "Rejected by a reviewer"}</div></article>`;
    })
    .join("")}`;
}
const readable = (s) =>
  s.replace(/([a-z])([A-Z])/g, "$1 $2").replace("Victim", "Household");
function entries(rows) {
  return `<section class="list">${rows.map((e) => btn("details", `<div><b>${readable(e.Action)}</b><sub>${e.ID} · ${region(e.Region).Name}</sub></div><span>${e.Role}<sub>${e.Org}</sub></span><b>${e.Amount ? fmt(e.Amount) : "—"}</b>${icon("arrow")}`, e.ID, "entry")).join("") || "<p>No matching events.</p>"}</section>`;
}
function matches() {
  return [...state.Log]
    .reverse()
    .filter(
      (e) =>
        (!scope || e.Region === scope) &&
        [
          e.ID,
          e.Action,
          readable(e.Action),
          e.Ref,
          e.Org,
          e.Role,
          JSON.stringify(e.Details),
        ]
          .join(" ")
          .toLowerCase()
          .includes(search.trim().toLowerCase()),
    );
}
function explorer() {
  return `<p>Committed chaincode events in this simulated session. IDs identify demo transactions, not peer blocks.</p>
 <div class="filters"><input id="search" aria-label="Search events" placeholder="Search ID, action or organization" value="${esc(search)}"><select id="scope" aria-label="Filter region"><option value="">All regions</option>${state.Regions.map((r) => `<option value="${r.ID}" ${r.ID === scope ? "selected" : ""}>${r.Name}</option>`).join("")}</select>${btn("export", icon("export") + " Export CSV", "", "secondary")}</div><div id="matches">${entries(matches())}</div>`;
}
function details(id) {
  const e = state.Log.find((t) => t.ID === id);
  const dial = document.querySelector("dialog");
  dial.innerHTML = `<div class="row"><small>SIMULATED FABRIC EVENT</small>${btn("close", "Close")}</div><h2>${readable(e.Action)}</h2><p>${e.ID} · ${e.Time} · ${e.Org}</p><p>${region(e.Region).Name} · ${e.Role} ${e.Amount ? fmt(e.Amount) : ""}</p><pre>${esc(JSON.stringify(e.Details, null, 2))}</pre>${btn("receipt", "Download record", id, "primary")}`;
  dial.showModal();
}
function download(rows, file) {
  const data = [
    [
      "Demo transaction",
      "UTC",
      "Event",
      "Role",
      "Organization",
      "Region",
      "Reference",
      "BDT",
      "Details",
    ],
    ...rows.map((e) => [
      e.ID,
      e.Time,
      e.Action,
      e.Role,
      e.Org,
      e.Region,
      e.Ref,
      e.Amount,
      JSON.stringify(e.Details),
    ]),
  ];
  const csv = data
    .map((row) =>
      row.map((v) => '"' + String(v).replaceAll('"', '""') + '"').join(","),
    )
    .join("\r\n");
  const url = URL.createObjectURL(
    new Blob([csv], { type: "text/csv;charset=utf-8" }),
  );
  const a = document.createElement("a");
  a.download = file + ".csv";
  a.href = url;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
function render() {
  if (!state) {
    welcome();
    return;
  }
  const [initial, name] = profiles[state.Role];
  const content = {
    map: overview,
    donor: donations,
    homes: reports,
    votes,
    ledger: explorer,
  };
  root.innerHTML = `<div class="shell"><aside>${brand}<small>WORKSPACE</small><nav>${Object.entries(
    pages,
  )
    .map(([id, n]) =>
      btn("page", icon(id) + n, id, id === page ? "active" : ""),
    )
    .join("")}</nav>
 <div class="bottom"><div class="user"><i>${initial}</i><div>${name}<sub>${state.Role} demo</sub></div></div>${btn("end", icon("exit") + "End session")}</div></aside>
 <main class="body"><header><div><small>BANGLADESH / FLOOD RELIEF</small><h1>${pages[page]}</h1></div>
 <label>Switch role<select id="role" aria-label="Switch role">${Object.keys(
   profiles,
 )
   .map((n) => `<option ${state.Role === n ? "selected" : ""}>${n}</option>`)
   .join("")}</select></label></header>
 <div class="row strip"><span>Fabric simulation · Fictional funds</span>${btn("refresh", "Refresh", "", "link")}</div>
 ${notice()}${page === "map" || page === "donor" ? metrics() : ""}${content[page]()}<footer>BlockRelief · Thesis demonstration · No real money or beneficiary records</footer></main></div><dialog aria-label="Transaction details"></dialog>`;
}
const messages = {
  accept: "Household registered and allocations recalculated.",
  report: "Field report submitted for admin review.",
  dismiss: "Report dismissed.",
  donate: "Simulated donation recorded.",
  finalize: "Region finalized. Payments can now be proposed.",
  propose: "Payment proposed. Switch to NGO and Bank to vote.",
  approve: "Approval recorded.",
  reject: "Proposal rejected.",
  execute: "Simulated payment released.",
};
async function send(action, fields = {}) {
  if (busy) return;
  busy = true;
  root.inert = true;
  error = message = "";
  try {
    const r = await fetch("/api/session", {
      method: action === "refresh" ? "GET" : "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Demo-Session": session,
      },
      body:
        action === "refresh"
          ? undefined
          : JSON.stringify({
              Action: action,
              Version: state?.Version || 0,
              ...fields,
            }),
    });
    if (r.status === 401 || r.status === 204) {
      state = null;
      session = "";
      sessionStorage.removeItem("br-session");
      selected = "SYLHET";
      search = scope = "";
      if (r.status === 204) return;
    }
    const data = await r.json();
    if (!r.ok) throw Error(data.error);
    state = data.State;
    session = data.Key;
    sessionStorage.setItem("br-session", session);
    if (["start", "switch", "resume"].includes(action))
      page = starting[state.Role];
    if (action === "propose") page = "votes";
    message = messages[action] || "";
  } catch (e) {
    error = e.message;
  } finally {
    root.inert = false;
    busy = false;
    render();
  }
}
root.onclick = (e) => {
  const el = e.target.closest("[data-action]");
  if (!el) return;
  const { action, id } = el.dataset;
  if (action === "close") return document.querySelector("dialog").close();
  if (action === "details") return details(id);
  if (action === "receipt")
    return download(
      state.Log.filter((t) => t.ID === id),
      id,
    );
  if (action === "export") return download(matches(), "blockrelief-events");
  if (action === "gifts")
    return download(
      state.Log.filter(
        (t) => t.Region === selected && t.Action === "DonationRecorded",
      ),
      "donations-" + selected,
    );
  if (action === "page" || action === "region") {
    if (action === "page") {
      page = id;
      window.scrollTo(0, 0);
    } else selected = id;
    message = error = "";
    render();
    return;
  }
  if (action === "start" || action === "switch")
    return send(action, { Role: id });
  const proposal = state?.Proposals.find((p) => p.proposalID === id);
  send(action, { ID: id, Region: proposal?.regionID || selected });
};
root.onkeydown = (e) => {
  if (e.target.matches("g.pin") && ["Enter", " "].includes(e.key)) {
    e.preventDefault();
    selected = e.target.dataset.id;
    render();
    document.querySelector(".pin.selected")?.focus();
  }
};
root.onchange = (e) => {
  const { id, value } = e.target;
  if (id === "role") send("switch", { Role: value });
  if (id === "region") {
    selected = value;
    message = error = "";
    render();
  }
  if (id === "scope") {
    scope = value;
    render();
  }
};
root.oninput = (e) => {
  if (e.target.id === "search") {
    search = e.target.value;
    document.querySelector("#matches").innerHTML = entries(matches());
  }
};
root.onsubmit = (e) => {
  e.preventDefault();
  const f = new FormData(e.target);
  send(e.target.dataset.form, {
    Region: selected,
    Amount: Number(f.get("Amount")),
    Priority: f.get("Priority") || "",
  });
};
await boundary().catch(() => {
  error = "Map unavailable. Use the campaign list.";
});
if (session) {
  await send("refresh");
  if (state) {
    page = starting[state.Role];
    render();
  }
} else welcome();
