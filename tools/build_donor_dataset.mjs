import fs from "node:fs/promises";
import path from "node:path";
import { Workbook, SpreadsheetFile } from "@oai/artifact-tool";

const root = process.cwd();
const dataDir = path.join(root, "data");
const outputDir = path.join(root, "outputs", "donor-wallets");
const generatedAt = "2026-09-25 00:00:00";

const headers = [
  "Donor_ID", "Donor_Name", "Mobile", "Platform_ID", "Platform_Label",
  "Account_Number", "Opening_Balance_BDT",
  "Current_Balance_BDT", "Status", "Created_At", "Last_Updated",
];

const records = [
  ["DNR-001", "Amina Rahman", "01710000001", "bkash", "bKash Simulation", "01710000001", 25000, 25000, "ACTIVE", generatedAt, generatedAt],
  ["DNR-002", "Karim Ahmed", "01810000002", "nagad", "Nagad Simulation", "01810000002", 18000, 18000, "ACTIVE", generatedAt, generatedAt],
  ["DNR-002", "Karim Ahmed", "01810000002", "bank_card", "Bank/Card Simulation", "CARD-4002", 120000, 120000, "ACTIVE", generatedAt, generatedAt],
  ["DNR-003", "Nusrat Jahan", "01910000003", "bkash", "bKash Simulation", "01910000003", 40000, 40000, "ACTIVE", generatedAt, generatedAt],
  ["DNR-003", "Nusrat Jahan", "01910000003", "rocket", "Rocket Simulation", "01910000003-7", 15000, 15000, "ACTIVE", generatedAt, generatedAt],
  ["DNR-004", "Hasan Ali", "01610000004", "rocket", "Rocket Simulation", "01610000004-2", 22000, 22000, "ACTIVE", generatedAt, generatedAt],
  ["DNR-005", "Farzana Islam", "01510000005", "bank_card", "Bank/Card Simulation", "CARD-4005", 200000, 200000, "ACTIVE", generatedAt, generatedAt],
  ["DNR-006", "Imran Hossain", "01310000006", "bkash", "bKash Simulation", "01310000006", 35000, 35000, "ACTIVE", generatedAt, generatedAt],
  ["DNR-006", "Imran Hossain", "01310000006", "nagad", "Nagad Simulation", "01310000006", 30000, 30000, "ACTIVE", generatedAt, generatedAt],
  ["DNR-006", "Imran Hossain", "01310000006", "rocket", "Rocket Simulation", "01310000006-1", 12000, 12000, "ACTIVE", generatedAt, generatedAt],
  ["DNR-007", "Tasnim Akter", "01410000007", "nagad", "Nagad Simulation", "01410000007", 28000, 28000, "ACTIVE", generatedAt, generatedAt],
  ["DNR-008", "Rezaul Karim", "01710000008", "bkash", "bKash Simulation", "01710000008", 50000, 50000, "ACTIVE", generatedAt, generatedAt],
  ["DNR-008", "Rezaul Karim", "01710000008", "nagad", "Nagad Simulation", "01710000008", 45000, 45000, "ACTIVE", generatedAt, generatedAt],
  ["DNR-008", "Rezaul Karim", "01710000008", "rocket", "Rocket Simulation", "01710000008-3", 25000, 25000, "ACTIVE", generatedAt, generatedAt],
  ["DNR-008", "Rezaul Karim", "01710000008", "bank_card", "Bank/Card Simulation", "CARD-4008", 150000, 150000, "ACTIVE", generatedAt, generatedAt],
];
const displayAccount = value => String(value).replace(
  /^(0\d{3})(\d{3})(\d{4})(-\d)?$/,
  (_, prefix, middle, suffix, rocket) => `${prefix}-${middle}-${suffix}${rocket || ""}`,
);
const workbookRecords = records.map(row => row.map((value, index) =>
  (index === 2 || index === 5) && /^0\d/.test(String(value)) ? displayAccount(value) : value
));

const csvEscape = value => {
  const text = String(value ?? "");
  return /[",\r\n]/.test(text) ? `"${text.replaceAll('"', '""')}"` : text;
};

await fs.mkdir(dataDir, { recursive: true });
await fs.mkdir(outputDir, { recursive: true });
const csv = [headers, ...records].map(row => row.map(csvEscape).join(",")).join("\r\n") + "\r\n";
await fs.writeFile(path.join(dataDir, "donor_accounts.csv"), csv, "utf8");

const transactionPath = path.join(dataDir, "donor_transactions.csv");
try {
  await fs.access(transactionPath);
} catch {
  const transactionHeaders = ["Transaction_ID", "Donation_ID", "Donor_ID", "Platform_ID", "Account_Number", "Amount_BDT", "Balance_Before_BDT", "Balance_After_BDT", "RegionID", "Status", "Created_At", "Fabric_Tx"];
  await fs.writeFile(transactionPath, transactionHeaders.join(",") + "\r\n", "utf8");
}

const workbook = Workbook.create();
const sheet = workbook.worksheets.add("Donor accounts");
sheet.getRange("A4:F19").format.numberFormat = "@";
sheet.getRange("A1:K1").merge();
sheet.getRange("A1").values = [["BlockRelief simulated donor accounts"]];
sheet.getRange("A2:K2").merge();
sheet.getRange("A2").values = [["Synthetic demo data. Current balances are updated by the donation API after Fabric confirmation."]];
sheet.getRange("A4:K19").values = [headers, ...workbookRecords];
sheet.getRange("A1:K1").format = { fill: "#12343B", font: { bold: true, color: "#FFFFFF", size: 16 }, rowHeight: 28 };
sheet.getRange("A2:K2").format = { fill: "#EAF4F4", font: { italic: true, color: "#355B63" }, rowHeight: 24 };
sheet.getRange("A4:K4").format = { fill: "#1F6B78", font: { bold: true, color: "#FFFFFF" }, wrapText: true, rowHeight: 30 };
sheet.getRange("A5:K19").format = { font: { color: "#17363D" }, rowHeight: 21 };
sheet.getRange("G5:H19").format.numberFormat = "#,##0.00";
sheet.getRange("A4:K19").format.borders = { style: "continuous", color: "#C7D9DC", weight: 1 };
const widths = [12, 20, 15, 14, 22, 18, 20, 20, 11, 20, 20];
widths.forEach((width, index) => {
  const col = String.fromCharCode(65 + index);
  sheet.getRange(`${col}:${col}`).format.columnWidth = width;
});
sheet.freezePanes.freezeRows(4);
sheet.tables.add("A4:K19", true, "DonorAccounts");

workbook.recalculate();
const check = await workbook.inspect({ kind: "table", range: "Donor accounts!A1:K19", include: "values,formulas", tableMaxRows: 20, tableMaxCols: 11 });
console.log(check.ndjson);
const errors = await workbook.inspect({ kind: "match", searchTerm: "#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A|#NUM!|#NULL!|#SPILL!|#CALC!", options: { useRegex: true, maxResults: 100 }, summary: "final formula error scan" });
console.log(errors.ndjson);
const preview = await workbook.render({ sheetName: "Donor accounts", range: "A1:K19", scale: 1, format: "png" });
await fs.writeFile(path.join(outputDir, "donor_accounts_preview.png"), new Uint8Array(await preview.arrayBuffer()));
const output = await SpreadsheetFile.exportXlsx(workbook);
await output.save(path.join(outputDir, "donor_accounts.xlsx"));
console.log(JSON.stringify({ accounts: records.length, donors: new Set(records.map(r => r[0])).size }));
