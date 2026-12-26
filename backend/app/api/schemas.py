"""Request and response contracts. Unknown fields and non-finite numbers are rejected."""

from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, create_model

from fraud_ml.features import PCA_COLUMNS

from ..domain.entities import Role, Verdict


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


# Built from the training feature list, so the API cannot drift from the model.
Transaction = create_model(
    "Transaction",
    __base__=Strict,
    Time=(float, Field(ge=0, le=1e9, description="Seconds since the first transaction")),
    Amount=(float, Field(ge=0, le=1e7)),
    **{column: (float, Field(ge=-1e3, le=1e3)) for column in PCA_COLUMNS},
)

Username = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_.\-]{3,32}$")]
Password = Annotated[str, StringConstraints(min_length=12, max_length=128)]
Reference = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9 _.\-]{0,64}$")]


Code = Annotated[str, StringConstraints(pattern=r"^\d{6}$")]  # from an authenticator app


class LoginRequest(Strict):
    username: Username
    password: Annotated[str, StringConstraints(min_length=1, max_length=128)]
    code: Code | None = None


OldPassword = Annotated[str, StringConstraints(min_length=1, max_length=128)]


class RegisterRequest(Strict):
    username: Username
    password: Password


class ResetRequest(Strict):
    username: Username
    recovery_code: Annotated[str, StringConstraints(min_length=1, max_length=64)]
    new_password: Password


class PasswordChange(Strict):
    current_password: OldPassword
    new_password: Password


class PasswordConfirm(Strict):
    password: OldPassword


class CodeConfirm(Strict):
    code: Code


class PasswordAndCode(Strict):
    password: OldPassword
    code: Code


class NewApiKey(Strict):
    name: str = Field(min_length=1, max_length=40, pattern=r"^[^\x00-\x1f<>]+$")
    password: str = Field(min_length=1, max_length=128)


class NewWebhook(Strict):
    url: str = Field(min_length=10, max_length=500, pattern=r"^[^\x00-\x20<>]+$")
    password: str = Field(min_length=1, max_length=128)


class WebhookView(BaseModel):
    url: str | None
    last_at: datetime | None
    last_ok: bool | None


class WebhookSecret(BaseModel):
    secret: str


class Delivery(BaseModel):
    delivered: bool


class ApiKeyView(BaseModel):
    id: int
    name: str
    prefix: str
    created_at: datetime
    last_used_at: datetime | None


class ApiKeyCreated(ApiKeyView):
    key: str


class TwoStepStatus(BaseModel):
    enabled: bool


class TwoStepSetup(BaseModel):
    secret: str  # to type into the app when its camera cannot be used
    uri: str
    qr: str  # the same address as a picture, in a data: URL


class RecoveryCodeResponse(BaseModel):
    recovery_code: str


class SessionResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"  # noqa: S105
    expires_in: int
    username: str
    role: Role
    recovery_code: str | None = None  # shown once, when an account is made or reset


class UserCreate(Strict):
    username: Username
    password: Password
    role: Role = Role.ANALYST


class UserState(Strict):
    active: bool


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    username: str
    role: Role
    active: bool


class PredictRequest(Strict):
    transaction: Transaction
    reference: Reference = ""


class BatchRequest(Strict):
    transactions: list[Transaction] = Field(min_length=1)


class ReviewRequest(Strict):
    verdict: Verdict
    note: Annotated[str, StringConstraints(max_length=500)] = ""


class Contribution(BaseModel):
    feature: str
    value: float


class PredictionResponse(BaseModel):
    id: int
    created_at: datetime
    created_by: str
    reference: str
    amount: float
    probability: float
    flagged: bool
    threshold: float
    model_version: str
    contributions: list[Contribution]
    verdict: Verdict | None
    note: str
    reviewed_by: str | None

    @classmethod
    def of(cls, prediction):
        fields = {name: getattr(prediction, name) for name in cls.model_fields if name != "contributions"}
        return cls(
            **fields,
            contributions=[Contribution(feature=f, value=v) for f, v in prediction.contributions],
        )


class PredictionPage(BaseModel):
    items: list[PredictionResponse]
    total: int


class BatchResponse(BaseModel):
    total: int
    flagged: int
    items: list[PredictionResponse]


class AuditResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    at: datetime
    actor: str
    action: str
    detail: str
    ip: str
