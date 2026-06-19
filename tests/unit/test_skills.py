"""Unit test stubs for skills — Phase 2."""
import pytest
from skills.risk_analysis import RiskAnalyzer, RiskBand
from skills.compliance_validation import ComplianceValidator, ComplianceStatus
from skills.fraud_detection import FraudDetector, FraudRisk
from skills.financial_assessment import FinancialAssessor


# ── RiskAnalyzer ─────────────────────────────────────────────────────

class TestRiskAnalyzer:
    def setup_method(self):
        self.analyzer = RiskAnalyzer()

    def test_low_risk_prime_applicant(self):
        r = self.analyzer.analyze(
            credit_score=800, monthly_income=150_000, monthly_debt=20_000,
            employment_tenure_months=72, loan_amount=3_000_000,
            property_value=6_000_000, missed_payments_12m=0,
        )
        assert r.band == RiskBand.LOW
        assert r.score < 0.25

    def test_high_risk_subprime(self):
        r = self.analyzer.analyze(
            credit_score=580, monthly_income=40_000, monthly_debt=25_000,
            employment_tenure_months=6, loan_amount=3_800_000,
            property_value=4_000_000, missed_payments_12m=2,
        )
        assert r.band in {RiskBand.HIGH, RiskBand.VERY_HIGH}

    def test_invalid_weights_raise(self):
        with pytest.raises(ValueError):
            RiskAnalyzer(weights={"credit_score": 0.99, "debt_to_income": 0.01,
                                   "employment_tenure": 0.01, "loan_to_value": 0.0,
                                   "payment_history": 0.0})


# ── ComplianceValidator ───────────────────────────────────────────────

class TestComplianceValidator:
    def setup_method(self):
        self.validator = ComplianceValidator()

    def test_fully_compliant(self):
        r = self.validator.validate(
            age=35, kyc_verified=True, annual_income=1_200_000,
            loan_amount=3_000_000, property_value=5_000_000,
            has_existing_default=False, state_code="MH",
        )
        assert r.status == ComplianceStatus.PASS
        assert r.compliance_score == 1.0

    def test_kyc_missing_fails(self):
        r = self.validator.validate(
            age=30, kyc_verified=False, annual_income=800_000,
            loan_amount=2_000_000, property_value=3_000_000,
            has_existing_default=False, state_code="KA",
        )
        assert r.status == ComplianceStatus.FAIL
        assert any("KYC" in v for v in r.violations)

    def test_blacklisted_state_warns(self):
        r = self.validator.validate(
            age=40, kyc_verified=True, annual_income=2_000_000,
            loan_amount=4_000_000, property_value=8_000_000,
            has_existing_default=False, state_code="JK",
        )
        assert r.status == ComplianceStatus.WARN


# ── FraudDetector ─────────────────────────────────────────────────────

class TestFraudDetector:
    def setup_method(self):
        self.detector = FraudDetector()

    def test_clean_applicant(self):
        r = self.detector.detect("APP001")
        assert r.risk_level == FraudRisk.CLEAR
        assert r.fraud_score < 0.20

    def test_blacklist_blocks(self):
        r = self.detector.detect("APP002", blacklist_hit=True)
        assert r.risk_level in {FraudRisk.BLOCKED, FraudRisk.SUSPECTED}

    def test_multiple_signals_trigger_review(self):
        r = self.detector.detect(
            "APP003",
            ip_country_mismatch=True,
            income_document_inconsistency=True,
            multiple_applications_7d=4,
        )
        assert r.risk_level in {FraudRisk.REVIEW, FraudRisk.SUSPECTED, FraudRisk.BLOCKED}


# ── FinancialAssessor ─────────────────────────────────────────────────

class TestFinancialAssessor:
    def setup_method(self):
        self.assessor = FinancialAssessor()

    def test_emi_calculation(self):
        r = self.assessor.assess(
            loan_amount=3_000_000, annual_interest_rate=8.5,
            tenure_months=240, gross_monthly_income=150_000,
        )
        assert 25_000 < r.emi < 27_000  # market-typical EMI band

    def test_unaffordable_loan_not_viable(self):
        r = self.assessor.assess(
            loan_amount=10_000_000, annual_interest_rate=9.0,
            tenure_months=120, gross_monthly_income=50_000,
            existing_monthly_obligations=15_000,
        )
        assert not r.viable
        assert r.recommended_loan_amount < 10_000_000

    def test_zero_interest_rate(self):
        r = self.assessor.assess(
            loan_amount=1_200_000, annual_interest_rate=0.0,
            tenure_months=120, gross_monthly_income=100_000,
        )
        assert r.emi == pytest.approx(10_000.0, rel=1e-3)
