"""Settlement statement labels, English and Hindi. Builds on the payslip labels."""
from apps.payroll.labels import LABELS as PAYSLIP_LABELS
from apps.payroll.labels import LINE_HI as PAYSLIP_LINE_HI

LABELS = {
    **PAYSLIP_LABELS,
    'title': ('Full and Final Settlement', 'पूर्ण एवं अंतिम निपटान'),
    'exit_date': ('Last working day', 'अंतिम कार्य दिवस'),
    'reason': ('Reason for exit', 'निकास का कारण'),
    'service': ('Service', 'सेवा अवधि'),
    'net_payable': ('Net payable to employee', 'कर्मचारी को शुद्ध देय'),
    'recoverable': ('Recoverable from employee', 'कर्मचारी से वसूली योग्य'),
    'note': ('The final month salary is paid through the monthly payroll and is not part of this statement.',
             'अंतिम माह का वेतन मासिक पेरोल से दिया जाता है और इस विवरण में शामिल नहीं है।'),
}

LINE_HI = {
    **PAYSLIP_LINE_HI,
    'LEAVE_ENC': 'अवकाश नकदीकरण', 'GRATUITY': 'ग्रेच्युटी', 'NOTICE_REC': 'नोटिस वेतन वसूली',
    'LWF': '\u0936\u094d\u0930\u092e \u0915\u0932\u094d\u092f\u093e\u0923 \u0928\u093f\u0927\u093f',
    'BONUS': '\u0935\u0948\u0927\u093e\u0928\u093f\u0915 \u092c\u094b\u0928\u0938', 'ARREARS': '\u092c\u0915\u093e\u092f\u093e',
}
