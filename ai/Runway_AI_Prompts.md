# Runway AI prompts: main version (with going concern)

Paste ONE block into a NEW chat, wait for the JSON reply, then record it. Repeat for all 20. Use the same AI model for every company, with web search off.

---

```text
You are a credit analyst assessing a UK private fintech company from figures in its filed annual accounts.

The company's name, registration number, dates and auditor have been removed. Base your assessment only on the information below. Do not search the web. If you think you recognise the company, say so in the JSON, but do not use anything you know about it beyond these figures.

Task: estimate how likely this company is to enter an insolvency process (administration or liquidation) within roughly 3 to 4 years after the date of these accounts.

Reply with this JSON only, and nothing else:
{
  "risk_score": <integer 0 to 100, where 0 = very unlikely and 100 = almost certain>,
  "risk_band": "<Low | Medium | High>",
  "main_concerns": ["<up to 3 short phrases>"],
  "main_strengths": ["<up to 3 short phrases>"],
  "reasoning": "<60 words or fewer>",
  "recognised_company": "<yes | no>",
  "recognised_as": "<company name, or null>"
}

COMPANY C01
- Sector: UK fintech, payments
- Company age at the accounts date: 19 years
- Accounts type: full accounts including a profit and loss account
- Amounts are in the company's reporting currency, rounded to the nearest thousand. Brackets mean negative.

Balance sheet
- Fixed assets: 0k
- Current assets: 91,802k
    of which stocks: 0k
    of which debtors due within one year: 87,309k
    of which cash at bank: 4,493k
- Creditors due within one year: 88,994k
- Creditors due after more than one year: 0k
- Provisions: 228k
- Total shareholders' funds (net assets): 2,580k
- Profit and loss reserve (accumulated profit or loss): 1,177k
- Cash at bank at the previous year-end: 3,546k

Profit and loss account
- Turnover: 3,105k
- Operating profit or loss: 282k
- Profit or loss for the year: 230k

Going concern: No material uncertainty about going concern is reported.
```

---

```text
You are a credit analyst assessing a UK private fintech company from figures in its filed annual accounts.

The company's name, registration number, dates and auditor have been removed. Base your assessment only on the information below. Do not search the web. If you think you recognise the company, say so in the JSON, but do not use anything you know about it beyond these figures.

Task: estimate how likely this company is to enter an insolvency process (administration or liquidation) within roughly 3 to 4 years after the date of these accounts.

Reply with this JSON only, and nothing else:
{
  "risk_score": <integer 0 to 100, where 0 = very unlikely and 100 = almost certain>,
  "risk_band": "<Low | Medium | High>",
  "main_concerns": ["<up to 3 short phrases>"],
  "main_strengths": ["<up to 3 short phrases>"],
  "reasoning": "<60 words or fewer>",
  "recognised_company": "<yes | no>",
  "recognised_as": "<company name, or null>"
}

COMPANY C02
- Sector: UK fintech, payments
- Company age at the accounts date: 16 years
- Accounts type: full accounts including a profit and loss account
- Amounts are in the company's reporting currency, rounded to the nearest thousand. Brackets mean negative.

Balance sheet
- Fixed assets: 9,404k
- Current assets: 52,238k
    of which stocks: 0k
    of which debtors due within one year: 46,920k
    of which cash at bank: 5,318k
- Creditors due within one year: 62,232k
- Creditors due after more than one year: 15,519k
- Provisions: 0k
- Total shareholders' funds (net assets): (16,108k)
- Profit and loss reserve (accumulated profit or loss): (65,345k)
- Cash at bank at the previous year-end: 21,528k

Profit and loss account
- Turnover: 5,165k
- Operating profit or loss: (7,738k)
- Profit or loss for the year: (8,592k)

Going concern: The auditor or directors flag significant doubt about the company's ability to continue as a going concern.
```

---

```text
You are a credit analyst assessing a UK private fintech company from figures in its filed annual accounts.

The company's name, registration number, dates and auditor have been removed. Base your assessment only on the information below. Do not search the web. If you think you recognise the company, say so in the JSON, but do not use anything you know about it beyond these figures.

Task: estimate how likely this company is to enter an insolvency process (administration or liquidation) within roughly 3 to 4 years after the date of these accounts.

Reply with this JSON only, and nothing else:
{
  "risk_score": <integer 0 to 100, where 0 = very unlikely and 100 = almost certain>,
  "risk_band": "<Low | Medium | High>",
  "main_concerns": ["<up to 3 short phrases>"],
  "main_strengths": ["<up to 3 short phrases>"],
  "reasoning": "<60 words or fewer>",
  "recognised_company": "<yes | no>",
  "recognised_as": "<company name, or null>"
}

COMPANY C03
- Sector: UK fintech, payments
- Company age at the accounts date: 10 years
- Accounts type: small company accounts, balance sheet only (no profit and loss account filed)
- Amounts are in the company's reporting currency, rounded to the nearest thousand. Brackets mean negative.

Balance sheet
- Fixed assets: 475k
- Current assets: 316k
    of which stocks: 0k
    of which debtors due within one year: 289k
    of which cash at bank: 27k
- Creditors due within one year: 322k
- Creditors due after more than one year: 444k
- Provisions: 0k
- Total shareholders' funds (net assets): 25k
- Profit and loss reserve (accumulated profit or loss): (2,157k)
- Cash at bank at the previous year-end: 151k

Going concern: No material uncertainty about going concern is reported.
```

---

```text
You are a credit analyst assessing a UK private fintech company from figures in its filed annual accounts.

The company's name, registration number, dates and auditor have been removed. Base your assessment only on the information below. Do not search the web. If you think you recognise the company, say so in the JSON, but do not use anything you know about it beyond these figures.

Task: estimate how likely this company is to enter an insolvency process (administration or liquidation) within roughly 3 to 4 years after the date of these accounts.

Reply with this JSON only, and nothing else:
{
  "risk_score": <integer 0 to 100, where 0 = very unlikely and 100 = almost certain>,
  "risk_band": "<Low | Medium | High>",
  "main_concerns": ["<up to 3 short phrases>"],
  "main_strengths": ["<up to 3 short phrases>"],
  "reasoning": "<60 words or fewer>",
  "recognised_company": "<yes | no>",
  "recognised_as": "<company name, or null>"
}

COMPANY C04
- Sector: UK fintech, banking infrastructure
- Company age at the accounts date: 4 years
- Accounts type: company balance sheet only (company profit and loss account not presented)
- Amounts are in the company's reporting currency, rounded to the nearest thousand. Brackets mean negative.

Balance sheet
- Fixed assets: 2,841k
- Current assets: 5,832k
    of which stocks: 0k
    of which debtors due within one year: 4,786k
    of which cash at bank: 1,046k
- Creditors due within one year: 1,368k
- Creditors due after more than one year: 0k
- Provisions: 0k
- Total shareholders' funds (net assets): 7,305k
- Profit and loss reserve (accumulated profit or loss): (4,055k)
- Cash at bank at the previous year-end: 412k

Going concern: No material uncertainty about going concern is reported.
```

---

```text
You are a credit analyst assessing a UK private fintech company from figures in its filed annual accounts.

The company's name, registration number, dates and auditor have been removed. Base your assessment only on the information below. Do not search the web. If you think you recognise the company, say so in the JSON, but do not use anything you know about it beyond these figures.

Task: estimate how likely this company is to enter an insolvency process (administration or liquidation) within roughly 3 to 4 years after the date of these accounts.

Reply with this JSON only, and nothing else:
{
  "risk_score": <integer 0 to 100, where 0 = very unlikely and 100 = almost certain>,
  "risk_band": "<Low | Medium | High>",
  "main_concerns": ["<up to 3 short phrases>"],
  "main_strengths": ["<up to 3 short phrases>"],
  "reasoning": "<60 words or fewer>",
  "recognised_company": "<yes | no>",
  "recognised_as": "<company name, or null>"
}

COMPANY C05
- Sector: UK fintech, payments
- Company age at the accounts date: 6 years
- Accounts type: small company accounts, balance sheet only (no profit and loss account filed)
- Amounts are in the company's reporting currency, rounded to the nearest thousand. Brackets mean negative.

Balance sheet
- Fixed assets: 941k
- Current assets: 845k
    of which stocks: 0k
    of which debtors due within one year: 469k
    of which cash at bank: 376k
- Creditors due within one year: 392k
- Creditors due after more than one year: 42k
- Provisions: 0k
- Total shareholders' funds (net assets): 1,352k
- Profit and loss reserve (accumulated profit or loss): 1,351k
- Cash at bank at the previous year-end: 98k

Going concern: No material uncertainty about going concern is reported.
```

---

```text
You are a credit analyst assessing a UK private fintech company from figures in its filed annual accounts.

The company's name, registration number, dates and auditor have been removed. Base your assessment only on the information below. Do not search the web. If you think you recognise the company, say so in the JSON, but do not use anything you know about it beyond these figures.

Task: estimate how likely this company is to enter an insolvency process (administration or liquidation) within roughly 3 to 4 years after the date of these accounts.

Reply with this JSON only, and nothing else:
{
  "risk_score": <integer 0 to 100, where 0 = very unlikely and 100 = almost certain>,
  "risk_band": "<Low | Medium | High>",
  "main_concerns": ["<up to 3 short phrases>"],
  "main_strengths": ["<up to 3 short phrases>"],
  "reasoning": "<60 words or fewer>",
  "recognised_company": "<yes | no>",
  "recognised_as": "<company name, or null>"
}

COMPANY C06
- Sector: UK fintech, lending
- Company age at the accounts date: 5 years
- Accounts type: full accounts including a profit and loss account
- Amounts are in the company's reporting currency, rounded to the nearest thousand. Brackets mean negative.

Balance sheet
- Fixed assets: 634k
- Current assets: 6,158k
    of which stocks: 0k
    of which debtors due within one year: 3,814k
    of which cash at bank: 2,345k
- Creditors due within one year: 713k
- Creditors due after more than one year: 0k
- Provisions: 0k
- Total shareholders' funds (net assets): 6,079k
- Profit and loss reserve (accumulated profit or loss): 2,913k
- Cash at bank at the previous year-end: 3,401k

Profit and loss account
- Turnover: 600k
- Operating profit or loss: (1,997k)
- Profit or loss for the year: (2,012k)

Going concern: No material uncertainty about going concern is reported.
```

---

```text
You are a credit analyst assessing a UK private fintech company from figures in its filed annual accounts.

The company's name, registration number, dates and auditor have been removed. Base your assessment only on the information below. Do not search the web. If you think you recognise the company, say so in the JSON, but do not use anything you know about it beyond these figures.

Task: estimate how likely this company is to enter an insolvency process (administration or liquidation) within roughly 3 to 4 years after the date of these accounts.

Reply with this JSON only, and nothing else:
{
  "risk_score": <integer 0 to 100, where 0 = very unlikely and 100 = almost certain>,
  "risk_band": "<Low | Medium | High>",
  "main_concerns": ["<up to 3 short phrases>"],
  "main_strengths": ["<up to 3 short phrases>"],
  "reasoning": "<60 words or fewer>",
  "recognised_company": "<yes | no>",
  "recognised_as": "<company name, or null>"
}

COMPANY C07
- Sector: UK fintech, insurtech
- Company age at the accounts date: 4 years
- Accounts type: small company accounts, balance sheet only (no profit and loss account filed)
- Amounts are in the company's reporting currency, rounded to the nearest thousand. Brackets mean negative.

Balance sheet
- Fixed assets: 18k
- Current assets: 3,381k
    of which stocks: 0k
    of which debtors due within one year: 403k
    of which cash at bank: 2,978k
- Creditors due within one year: 444k
- Creditors due after more than one year: 47k
- Provisions: 0k
- Total shareholders' funds (net assets): 2,908k
- Profit and loss reserve (accumulated profit or loss): (4,882k)
- Cash at bank at the previous year-end: 1,695k

Going concern: No material uncertainty about going concern is reported.
```

---

```text
You are a credit analyst assessing a UK private fintech company from figures in its filed annual accounts.

The company's name, registration number, dates and auditor have been removed. Base your assessment only on the information below. Do not search the web. If you think you recognise the company, say so in the JSON, but do not use anything you know about it beyond these figures.

Task: estimate how likely this company is to enter an insolvency process (administration or liquidation) within roughly 3 to 4 years after the date of these accounts.

Reply with this JSON only, and nothing else:
{
  "risk_score": <integer 0 to 100, where 0 = very unlikely and 100 = almost certain>,
  "risk_band": "<Low | Medium | High>",
  "main_concerns": ["<up to 3 short phrases>"],
  "main_strengths": ["<up to 3 short phrases>"],
  "reasoning": "<60 words or fewer>",
  "recognised_company": "<yes | no>",
  "recognised_as": "<company name, or null>"
}

COMPANY C08
- Sector: UK fintech, lending
- Company age at the accounts date: 6 years
- Accounts type: company balance sheet only (company profit and loss account not presented)
- Amounts are in the company's reporting currency, rounded to the nearest thousand. Brackets mean negative.

Balance sheet
- Fixed assets: 556k
- Current assets: 4,722k
    of which stocks: 0k
    of which debtors due within one year: 1,688k
    of which cash at bank: 3,034k
- Creditors due within one year: 1,092k
- Creditors due after more than one year: 38,253k
- Provisions: 0k
- Total shareholders' funds (net assets): (34,066k)
- Profit and loss reserve (accumulated profit or loss): (34,068k)
- Cash at bank at the previous year-end: 2,517k

Going concern: No material uncertainty about going concern is reported.
```

---

```text
You are a credit analyst assessing a UK private fintech company from figures in its filed annual accounts.

The company's name, registration number, dates and auditor have been removed. Base your assessment only on the information below. Do not search the web. If you think you recognise the company, say so in the JSON, but do not use anything you know about it beyond these figures.

Task: estimate how likely this company is to enter an insolvency process (administration or liquidation) within roughly 3 to 4 years after the date of these accounts.

Reply with this JSON only, and nothing else:
{
  "risk_score": <integer 0 to 100, where 0 = very unlikely and 100 = almost certain>,
  "risk_band": "<Low | Medium | High>",
  "main_concerns": ["<up to 3 short phrases>"],
  "main_strengths": ["<up to 3 short phrases>"],
  "reasoning": "<60 words or fewer>",
  "recognised_company": "<yes | no>",
  "recognised_as": "<company name, or null>"
}

COMPANY C09
- Sector: UK fintech, other fintech
- Company age at the accounts date: 5 years
- Accounts type: small company accounts, balance sheet only (no profit and loss account filed)
- Amounts are in the company's reporting currency, rounded to the nearest thousand. Brackets mean negative.

Balance sheet
- Fixed assets: 0k
- Current assets: 1,376k
    of which stocks: 0k
    of which debtors due within one year: 65k
    of which cash at bank: 1,311k
- Creditors due within one year: 339k
- Creditors due after more than one year: 0k
- Provisions: 0k
- Total shareholders' funds (net assets): 1,037k
- Profit and loss reserve (accumulated profit or loss): (5,823k)
- Cash at bank at the previous year-end: 399k

Going concern: No material uncertainty about going concern is reported.
```

---

```text
You are a credit analyst assessing a UK private fintech company from figures in its filed annual accounts.

The company's name, registration number, dates and auditor have been removed. Base your assessment only on the information below. Do not search the web. If you think you recognise the company, say so in the JSON, but do not use anything you know about it beyond these figures.

Task: estimate how likely this company is to enter an insolvency process (administration or liquidation) within roughly 3 to 4 years after the date of these accounts.

Reply with this JSON only, and nothing else:
{
  "risk_score": <integer 0 to 100, where 0 = very unlikely and 100 = almost certain>,
  "risk_band": "<Low | Medium | High>",
  "main_concerns": ["<up to 3 short phrases>"],
  "main_strengths": ["<up to 3 short phrases>"],
  "reasoning": "<60 words or fewer>",
  "recognised_company": "<yes | no>",
  "recognised_as": "<company name, or null>"
}

COMPANY C10
- Sector: UK fintech, lending
- Company age at the accounts date: 4 years
- Accounts type: full accounts including a profit and loss account (accounting period of 15 months)
- Amounts are in the company's reporting currency, rounded to the nearest thousand. Brackets mean negative.

Balance sheet
- Fixed assets: 998k
- Current assets: 2,383k
    of which stocks: 0k
    of which debtors due within one year: 2,209k
    of which cash at bank: 174k
- Creditors due within one year: 4,137k
- Creditors due after more than one year: 0k
- Provisions: 0k
- Total shareholders' funds (net assets): (755k)
- Profit and loss reserve (accumulated profit or loss): (880k)
- Cash at bank at the previous year-end: 0k

Profit and loss account
- Turnover: 67k
- Operating profit or loss: (880k)
- Profit or loss for the year: (880k)

Going concern: No material uncertainty about going concern is reported.
```

---

```text
You are a credit analyst assessing a UK private fintech company from figures in its filed annual accounts.

The company's name, registration number, dates and auditor have been removed. Base your assessment only on the information below. Do not search the web. If you think you recognise the company, say so in the JSON, but do not use anything you know about it beyond these figures.

Task: estimate how likely this company is to enter an insolvency process (administration or liquidation) within roughly 3 to 4 years after the date of these accounts.

Reply with this JSON only, and nothing else:
{
  "risk_score": <integer 0 to 100, where 0 = very unlikely and 100 = almost certain>,
  "risk_band": "<Low | Medium | High>",
  "main_concerns": ["<up to 3 short phrases>"],
  "main_strengths": ["<up to 3 short phrases>"],
  "reasoning": "<60 words or fewer>",
  "recognised_company": "<yes | no>",
  "recognised_as": "<company name, or null>"
}

COMPANY C11
- Sector: UK fintech, payments
- Company age at the accounts date: 6 years
- Accounts type: small company accounts, balance sheet only (no profit and loss account filed)
- Amounts are in the company's reporting currency, rounded to the nearest thousand. Brackets mean negative.

Balance sheet
- Fixed assets: 162k
- Current assets: 1,375k
    of which stocks: 0k
    of which debtors due within one year: 879k
    of which cash at bank: 466k
- Creditors due within one year: 2,417k
- Creditors due after more than one year: 50k
- Provisions: 0k
- Total shareholders' funds (net assets): (930k)
- Profit and loss reserve (accumulated profit or loss): (44,425k)
- Cash at bank at the previous year-end: 164k

Going concern: The auditor or directors flag significant doubt about the company's ability to continue as a going concern.
```

---

```text
You are a credit analyst assessing a UK private fintech company from figures in its filed annual accounts.

The company's name, registration number, dates and auditor have been removed. Base your assessment only on the information below. Do not search the web. If you think you recognise the company, say so in the JSON, but do not use anything you know about it beyond these figures.

Task: estimate how likely this company is to enter an insolvency process (administration or liquidation) within roughly 3 to 4 years after the date of these accounts.

Reply with this JSON only, and nothing else:
{
  "risk_score": <integer 0 to 100, where 0 = very unlikely and 100 = almost certain>,
  "risk_band": "<Low | Medium | High>",
  "main_concerns": ["<up to 3 short phrases>"],
  "main_strengths": ["<up to 3 short phrases>"],
  "reasoning": "<60 words or fewer>",
  "recognised_company": "<yes | no>",
  "recognised_as": "<company name, or null>"
}

COMPANY C12
- Sector: UK fintech, other fintech
- Company age at the accounts date: 2 years
- Accounts type: small company accounts, balance sheet only (no profit and loss account filed)
- Amounts are in the company's reporting currency, rounded to the nearest thousand. Brackets mean negative.

Balance sheet
- Fixed assets: 0k
- Current assets: 1,213k
    of which stocks: 0k
    of which debtors due within one year: 1,211k
    of which cash at bank: 2k
- Creditors due within one year: 951k
- Creditors due after more than one year: 0k
- Provisions: 0k
- Total shareholders' funds (net assets): 262k
- Profit and loss reserve (accumulated profit or loss): 262k
- Cash at bank at the previous year-end: 2k

Going concern: No material uncertainty about going concern is reported.
```

---

```text
You are a credit analyst assessing a UK private fintech company from figures in its filed annual accounts.

The company's name, registration number, dates and auditor have been removed. Base your assessment only on the information below. Do not search the web. If you think you recognise the company, say so in the JSON, but do not use anything you know about it beyond these figures.

Task: estimate how likely this company is to enter an insolvency process (administration or liquidation) within roughly 3 to 4 years after the date of these accounts.

Reply with this JSON only, and nothing else:
{
  "risk_score": <integer 0 to 100, where 0 = very unlikely and 100 = almost certain>,
  "risk_band": "<Low | Medium | High>",
  "main_concerns": ["<up to 3 short phrases>"],
  "main_strengths": ["<up to 3 short phrases>"],
  "reasoning": "<60 words or fewer>",
  "recognised_company": "<yes | no>",
  "recognised_as": "<company name, or null>"
}

COMPANY C13
- Sector: UK fintech, insurtech
- Company age at the accounts date: 7 years
- Accounts type: small company accounts, balance sheet only (no profit and loss account filed)
- Amounts are in the company's reporting currency, rounded to the nearest thousand. Brackets mean negative.

Balance sheet
- Fixed assets: 106k
- Current assets: 1,459k
    of which stocks: 0k
    of which debtors due within one year: 696k
    of which cash at bank: 762k
- Creditors due within one year: 765k
- Creditors due after more than one year: 0k
- Provisions: 0k
- Total shareholders' funds (net assets): 799k
- Profit and loss reserve (accumulated profit or loss): (4,701k)
- Cash at bank at the previous year-end: 1,007k

Going concern: No material uncertainty about going concern is reported.
```

---

```text
You are a credit analyst assessing a UK private fintech company from figures in its filed annual accounts.

The company's name, registration number, dates and auditor have been removed. Base your assessment only on the information below. Do not search the web. If you think you recognise the company, say so in the JSON, but do not use anything you know about it beyond these figures.

Task: estimate how likely this company is to enter an insolvency process (administration or liquidation) within roughly 3 to 4 years after the date of these accounts.

Reply with this JSON only, and nothing else:
{
  "risk_score": <integer 0 to 100, where 0 = very unlikely and 100 = almost certain>,
  "risk_band": "<Low | Medium | High>",
  "main_concerns": ["<up to 3 short phrases>"],
  "main_strengths": ["<up to 3 short phrases>"],
  "reasoning": "<60 words or fewer>",
  "recognised_company": "<yes | no>",
  "recognised_as": "<company name, or null>"
}

COMPANY C14
- Sector: UK fintech, wealth and investment
- Company age at the accounts date: 7 years
- Accounts type: company balance sheet only (company profit and loss account not presented)
- Amounts are in the company's reporting currency, rounded to the nearest thousand. Brackets mean negative.

Balance sheet
- Fixed assets: 12,814k
- Current assets: 4,521k
    of which stocks: 0k
    of which debtors due within one year: 211k
    of which cash at bank: 4,310k
- Creditors due within one year: 15,007k
- Creditors due after more than one year: 1,500k
- Provisions: 0k
- Total shareholders' funds (net assets): 828k
- Profit and loss reserve (accumulated profit or loss): (10,919k)
- Cash at bank at the previous year-end: 1,345k

Going concern: No material uncertainty about going concern is reported.
```

---

```text
You are a credit analyst assessing a UK private fintech company from figures in its filed annual accounts.

The company's name, registration number, dates and auditor have been removed. Base your assessment only on the information below. Do not search the web. If you think you recognise the company, say so in the JSON, but do not use anything you know about it beyond these figures.

Task: estimate how likely this company is to enter an insolvency process (administration or liquidation) within roughly 3 to 4 years after the date of these accounts.

Reply with this JSON only, and nothing else:
{
  "risk_score": <integer 0 to 100, where 0 = very unlikely and 100 = almost certain>,
  "risk_band": "<Low | Medium | High>",
  "main_concerns": ["<up to 3 short phrases>"],
  "main_strengths": ["<up to 3 short phrases>"],
  "reasoning": "<60 words or fewer>",
  "recognised_company": "<yes | no>",
  "recognised_as": "<company name, or null>"
}

COMPANY C15
- Sector: UK fintech, payments
- Company age at the accounts date: 3 years
- Accounts type: micro-entity accounts (very limited detail; balance sheet only)
- Amounts are in the company's reporting currency, rounded to the nearest thousand. Brackets mean negative.

Balance sheet
- Fixed assets: 536k
- Current assets: 189k
    of which stocks: not shown in these accounts
    of which debtors due within one year: not shown in these accounts
    of which cash at bank: not shown in these accounts
- Creditors due within one year: 31k
- Creditors due after more than one year: 333k
- Provisions: 0k
- Total shareholders' funds (net assets): 361k
- Profit and loss reserve (accumulated profit or loss): not shown in these accounts
- Cash at bank at the previous year-end: not shown in these accounts

Going concern: Not disclosed (micro-entity accounts).
```

---

```text
You are a credit analyst assessing a UK private fintech company from figures in its filed annual accounts.

The company's name, registration number, dates and auditor have been removed. Base your assessment only on the information below. Do not search the web. If you think you recognise the company, say so in the JSON, but do not use anything you know about it beyond these figures.

Task: estimate how likely this company is to enter an insolvency process (administration or liquidation) within roughly 3 to 4 years after the date of these accounts.

Reply with this JSON only, and nothing else:
{
  "risk_score": <integer 0 to 100, where 0 = very unlikely and 100 = almost certain>,
  "risk_band": "<Low | Medium | High>",
  "main_concerns": ["<up to 3 short phrases>"],
  "main_strengths": ["<up to 3 short phrases>"],
  "reasoning": "<60 words or fewer>",
  "recognised_company": "<yes | no>",
  "recognised_as": "<company name, or null>"
}

COMPANY C16
- Sector: UK fintech, insurtech
- Company age at the accounts date: 6 years
- Accounts type: small company accounts, balance sheet only (no profit and loss account filed)
- Amounts are in the company's reporting currency, rounded to the nearest thousand. Brackets mean negative.

Balance sheet
- Fixed assets: 125k
- Current assets: 953k
    of which stocks: 0k
    of which debtors due within one year: 620k
    of which cash at bank: 334k
- Creditors due within one year: 229k
- Creditors due after more than one year: 575k
- Provisions: 0k
- Total shareholders' funds (net assets): 273k
- Profit and loss reserve (accumulated profit or loss): (1,791k)
- Cash at bank at the previous year-end: 0k

Going concern: No material uncertainty about going concern is reported.
```

---

```text
You are a credit analyst assessing a UK private fintech company from figures in its filed annual accounts.

The company's name, registration number, dates and auditor have been removed. Base your assessment only on the information below. Do not search the web. If you think you recognise the company, say so in the JSON, but do not use anything you know about it beyond these figures.

Task: estimate how likely this company is to enter an insolvency process (administration or liquidation) within roughly 3 to 4 years after the date of these accounts.

Reply with this JSON only, and nothing else:
{
  "risk_score": <integer 0 to 100, where 0 = very unlikely and 100 = almost certain>,
  "risk_band": "<Low | Medium | High>",
  "main_concerns": ["<up to 3 short phrases>"],
  "main_strengths": ["<up to 3 short phrases>"],
  "reasoning": "<60 words or fewer>",
  "recognised_company": "<yes | no>",
  "recognised_as": "<company name, or null>"
}

COMPANY C17
- Sector: UK fintech, payments
- Company age at the accounts date: 2 years
- Accounts type: small company accounts, balance sheet only (no profit and loss account filed)
- Amounts are in the company's reporting currency, rounded to the nearest thousand. Brackets mean negative.

Balance sheet
- Fixed assets: 7k
- Current assets: 449k
    of which stocks: 0k
    of which debtors due within one year: 25k
    of which cash at bank: 424k
- Creditors due within one year: 22k
- Creditors due after more than one year: 0k
- Provisions: 0k
- Total shareholders' funds (net assets): 435k
- Profit and loss reserve (accumulated profit or loss): (281k)
- Cash at bank at the previous year-end: 1k

Going concern: No material uncertainty about going concern is reported.
```

---

```text
You are a credit analyst assessing a UK private fintech company from figures in its filed annual accounts.

The company's name, registration number, dates and auditor have been removed. Base your assessment only on the information below. Do not search the web. If you think you recognise the company, say so in the JSON, but do not use anything you know about it beyond these figures.

Task: estimate how likely this company is to enter an insolvency process (administration or liquidation) within roughly 3 to 4 years after the date of these accounts.

Reply with this JSON only, and nothing else:
{
  "risk_score": <integer 0 to 100, where 0 = very unlikely and 100 = almost certain>,
  "risk_band": "<Low | Medium | High>",
  "main_concerns": ["<up to 3 short phrases>"],
  "main_strengths": ["<up to 3 short phrases>"],
  "reasoning": "<60 words or fewer>",
  "recognised_company": "<yes | no>",
  "recognised_as": "<company name, or null>"
}

COMPANY C18
- Sector: UK fintech, wealth and investment
- Company age at the accounts date: 8 years
- Accounts type: small company accounts, balance sheet only (no profit and loss account filed)
- Amounts are in the company's reporting currency, rounded to the nearest thousand. Brackets mean negative.

Balance sheet
- Fixed assets: 190k
- Current assets: 7,290k
    of which stocks: 0k
    of which debtors due within one year: 1,121k
    of which cash at bank: 6,169k
- Creditors due within one year: 3,873k
- Creditors due after more than one year: 2,075k
- Provisions: 0k
- Total shareholders' funds (net assets): 1,533k
- Profit and loss reserve (accumulated profit or loss): (27,950k)
- Cash at bank at the previous year-end: 4,364k

Going concern: The auditor or directors flag significant doubt about the company's ability to continue as a going concern.
```

---

```text
You are a credit analyst assessing a UK private fintech company from figures in its filed annual accounts.

The company's name, registration number, dates and auditor have been removed. Base your assessment only on the information below. Do not search the web. If you think you recognise the company, say so in the JSON, but do not use anything you know about it beyond these figures.

Task: estimate how likely this company is to enter an insolvency process (administration or liquidation) within roughly 3 to 4 years after the date of these accounts.

Reply with this JSON only, and nothing else:
{
  "risk_score": <integer 0 to 100, where 0 = very unlikely and 100 = almost certain>,
  "risk_band": "<Low | Medium | High>",
  "main_concerns": ["<up to 3 short phrases>"],
  "main_strengths": ["<up to 3 short phrases>"],
  "reasoning": "<60 words or fewer>",
  "recognised_company": "<yes | no>",
  "recognised_as": "<company name, or null>"
}

COMPANY C19
- Sector: UK fintech, banking infrastructure
- Company age at the accounts date: 4 years
- Accounts type: full accounts including a profit and loss account
- Amounts are in the company's reporting currency, rounded to the nearest thousand. Brackets mean negative.

Balance sheet
- Fixed assets: 0k
- Current assets: 5,993k
    of which stocks: 0k
    of which debtors due within one year: 5,241k
    of which cash at bank: 753k
- Creditors due within one year: 10,949k
- Creditors due after more than one year: 0k
- Provisions: 0k
- Total shareholders' funds (net assets): (4,955k)
- Profit and loss reserve (accumulated profit or loss): (4,955k)
- Cash at bank at the previous year-end: 156k

Profit and loss account
- Turnover: 6,123k
- Operating profit or loss: (2,336k)
- Profit or loss for the year: (2,336k)

Going concern: No material uncertainty about going concern is reported.
```

---

```text
You are a credit analyst assessing a UK private fintech company from figures in its filed annual accounts.

The company's name, registration number, dates and auditor have been removed. Base your assessment only on the information below. Do not search the web. If you think you recognise the company, say so in the JSON, but do not use anything you know about it beyond these figures.

Task: estimate how likely this company is to enter an insolvency process (administration or liquidation) within roughly 3 to 4 years after the date of these accounts.

Reply with this JSON only, and nothing else:
{
  "risk_score": <integer 0 to 100, where 0 = very unlikely and 100 = almost certain>,
  "risk_band": "<Low | Medium | High>",
  "main_concerns": ["<up to 3 short phrases>"],
  "main_strengths": ["<up to 3 short phrases>"],
  "reasoning": "<60 words or fewer>",
  "recognised_company": "<yes | no>",
  "recognised_as": "<company name, or null>"
}

COMPANY C20
- Sector: UK fintech, lending
- Company age at the accounts date: 5 years
- Accounts type: small company accounts, balance sheet only (no profit and loss account filed)
- Amounts are in the company's reporting currency, rounded to the nearest thousand. Brackets mean negative.

Balance sheet
- Fixed assets: 96k
- Current assets: 1,043k
    of which stocks: 0k
    of which debtors due within one year: 597k
    of which cash at bank: 446k
- Creditors due within one year: 78k
- Creditors due after more than one year: 0k
- Provisions: 0k
- Total shareholders' funds (net assets): 1,060k
- Profit and loss reserve (accumulated profit or loss): (187k)
- Cash at bank at the previous year-end: 142k

Going concern: No material uncertainty about going concern is reported.
```
