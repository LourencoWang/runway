import { parseIxbrl, balanceSheetFrom } from "../worker/worker.js";
const ctx = (id, date, member) => `<xbrli:context id="${id}"><xbrli:entity><xbrli:identifier scheme="x">07000476</xbrli:identifier>${member ? `<xbrli:segment><xbrldi:explicitMember dimension="core:EquityClassesDimension">core:${member}</xbrldi:explicitMember></xbrli:segment>` : ""}</xbrli:entity><xbrli:period><xbrli:instant>${date}</xbrli:instant></xbrli:period></xbrli:context>`;
const f = (name, ref, v, sign) => `<ix:nonFraction name="core:${name}" contextRef="${ref}" unitRef="GBP" decimals="0"${sign ? ' sign="-"' : ""}>${v}</ix:nonFraction>`;
const doc = `<html><body>${ctx("c1","2025-08-31")}${ctx("c0","2024-08-31")}${ctx("r1","2025-08-31","RetainedEarningsAccumulatedLosses")}${ctx("r0","2024-08-31","RetainedEarningsAccumulatedLosses")}${ctx("s1","2025-08-31","ShareCapital")}
${f("FixedAssets","c1","1,888")}${f("CurrentAssets","c1","32,565")}${f("Debtors","c1","14,149")}${f("CashBankOnHand","c1","18,416")}${f("CashBankOnHand","c0","17,217")}
<ix:nonFraction name="core:Creditors" contextRef="cw" unitRef="GBP">40,300</ix:nonFraction>${f("CreditorsDueWithinOneYear","c1","40,300")}
${f("Equity","c1","5,847",true)}${f("Equity","r1","5,849",true)}${f("Equity","r0","749")}${f("Equity","s1","2")}</body></html>`;
const facts = parseIxbrl(doc), bs = balanceSheetFrom(facts, "2025-08-31");
console.log(JSON.stringify(bs));
const ok = bs.reserve === -5849 && bs.equity === -5847 && bs.cashPrior === 17217 && bs.fixed === 1888 && bs.current === 32565;
console.log(ok ? "PASS" : "FAIL");
// staff numbers with a wrong "divide by 100" marker are read as printed; a real average such as 12.5 is left alone
const staff = (v, scale) => parseIxbrl(doc.replace("</body>", `<ix:nonFraction name="core:AverageNumberEmployeesDuringPeriod" contextRef="c1" unitRef="pure" decimals="0"${scale ? ` scale="${scale}"` : ""}>${v}</ix:nonFraction></body>`))._x.vals["employees|2025-08-31"];
const sok = staff("2", "-2") === 2 && staff("16", "-2") === 16 && staff("12.5") === 12.5 && staff("7", "0") === 7;
console.log("staff numbers:", sok ? "PASS" : "FAIL"); if (!sok) process.exit(1);
// an undimensioned retained-earnings fact still wins when present
const facts2 = parseIxbrl(doc.replace("</body>", f("RetainedEarningsAccumulatedLosses","c1","1,234",true) + "</body>"));
console.log("undimensioned preferred:", balanceSheetFrom(facts2, "2025-08-31").reserve === -1234 ? "PASS" : "FAIL");
