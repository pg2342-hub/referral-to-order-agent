"""The fields read from a referral, by type, and which ones each item needs."""

DATES = {"patient_dob", "order_date", "osa_visit_date", "sleep_test_date", "o2_test_date", "discharge_date", "diabetes_visit_date"}
NUMBERS = {"ahi_rdi", "total_events", "recording_hours", "spo2_rest", "spo2_exercise", "po2_rest"}
BOOLEANS = {"osa_symptoms", "osa_comorbidity", "cpap_trial_failed", "o2_room_air", "o2_test_inpatient", "o2_group2_condition",
            "insulin_treated", "hypo_level3", "hypo_level2_recurrent"}
ENUMS = {
    "hcpcs": ["E0601", "E0470", "E1390", "E2103"],
    "order_signature": ["signed", "unsigned", "stamp"],
    "diabetes_visit_type": ["in_person", "telehealth"],
}
TEXT = {"patient_name", "member_id", "payer_on_referral", "diagnosis_code", "practitioner_name", "practitioner_npi"}
FIELDS = sorted(DATES | NUMBERS | BOOLEANS | set(ENUMS) | TEXT)

COMMON = ["patient_name", "patient_dob", "member_id", "payer_on_referral", "hcpcs", "diagnosis_code", "order_date",
          "practitioner_name", "practitioner_npi", "order_signature"]
BY_ITEM = {
    "pap": ["osa_visit_date", "sleep_test_date", "ahi_rdi", "total_events", "recording_hours", "osa_symptoms", "osa_comorbidity", "cpap_trial_failed"],
    "oxygen": ["o2_test_date", "o2_room_air", "o2_test_inpatient", "spo2_rest", "spo2_exercise", "po2_rest", "discharge_date", "o2_group2_condition"],
    "cgm": ["insulin_treated", "hypo_level3", "hypo_level2_recurrent", "diabetes_visit_date", "diabetes_visit_type"],
}
FAMILY = {"E0601": "pap", "E0470": "pap", "E1390": "oxygen", "E2103": "cgm"}
ITEM_NAMES = {"E0601": "CPAP device", "E0470": "bilevel device without backup rate", "E1390": "oxygen concentrator", "E2103": "continuous glucose monitor"}
