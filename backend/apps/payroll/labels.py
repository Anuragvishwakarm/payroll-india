"""Payslip labels in English and Hindi. Add a language here to support it (Marathi: a third tuple item)."""

LABELS = {
    'payslip': ('Payslip', 'वेतन पर्ची'),
    'period': ('Pay period', 'वेतन अवधि'),
    'code': ('Employee code', 'कर्मचारी कोड'),
    'name': ('Name', 'नाम'),
    'designation': ('Designation', 'पदनाम'),
    'department': ('Department', 'विभाग'),
    'joining': ('Date of joining', 'नियुक्ति तिथि'),
    'pan': ('PAN', 'पैन'),
    'uan': ('UAN', 'यूएएन'),
    'bank': ('Bank account', 'बैंक खाता'),
    'paid_days': ('Paid days', 'भुगतान दिवस'),
    'lop_days': ('LOP days', 'बिना वेतन दिवस'),
    'earnings': ('Earnings', 'आय'),
    'deductions': ('Deductions', 'कटौतियाँ'),
    'amount': ('Amount (Rs)', 'राशि (रु.)'),
    'gross': ('Gross earnings', 'कुल आय'),
    'total_deductions': ('Total deductions', 'कुल कटौतियाँ'),
    'net_pay': ('Net pay', 'शुद्ध वेतन'),
    'employer': ('Employer contributions (not deducted from your pay)', 'नियोक्ता अंशदान (आपके वेतन से नहीं कटता)'),
    'footer': ('This is a computer-generated payslip and needs no signature.',
               'यह कंप्यूटर द्वारा बनाई गई वेतन पर्ची है, हस्ताक्षर आवश्यक नहीं।'),
}

# Hindi names for standard payslip lines, by line code
LINE_HI = {
    'LWF': '\u0936\u094d\u0930\u092e \u0915\u0932\u094d\u092f\u093e\u0923 \u0928\u093f\u0927\u093f',
    'LWF_ER': '\u0936\u094d\u0930\u092e \u0915\u0932\u094d\u092f\u093e\u0923 \u0928\u093f\u0927\u093f (\u0928\u093f\u092f\u094b\u0915\u094d\u0924\u093e)',
    'BASIC': 'मूल वेतन', 'DA': 'महंगाई भत्ता', 'HRA': 'मकान किराया भत्ता', 'CONV': 'यात्रा भत्ता',
    'SPL': 'विशेष भत्ता', 'PF': 'भविष्य निधि', 'ESI': 'कर्मचारी राज्य बीमा', 'PT': 'व्यावसायिक कर',
    'TDS': 'आयकर (टीडीएस)', 'EPF_ER': 'ईपीएफ (नियोक्ता)', 'EPS_ER': 'ईपीएस (नियोक्ता)',
    'EDLI_ER': 'ईडीएलआई (नियोक्ता)', 'PF_ADMIN': 'पीएफ प्रशासनिक शुल्क', 'ESI_ER': 'ईएसआई (नियोक्ता)',
}