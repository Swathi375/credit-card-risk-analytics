/* =====================================================================
   03 Star schema - CreditRiskDW
   Business process : monthly credit card account statements
   Fact 1 grain     : ONE ROW PER CUSTOMER PER STATEMENT MONTH (periodic snapshot)
   Fact 2 grain     : ONE ROW PER CUSTOMER PER OBSERVATION (default outcome, Oct-2005)
   Conformed dims   : DimDate, DimCustomer (shared by both facts)
   ===================================================================== */
USE CreditRiskDW;
GO
DROP TABLE IF EXISTS dbo.FactCreditOutcome;
DROP TABLE IF EXISTS dbo.FactMonthlyStatement;
DROP TABLE IF EXISTS dbo.DimCustomer;
DROP TABLE IF EXISTS dbo.DimRepaymentStatus;
DROP TABLE IF EXISTS dbo.DimDate;
DROP TABLE IF EXISTS dbo.EtlAuditLog;
GO

/* ---------- DimDate: role-playing (statement date, observation date) ---------- */
CREATE TABLE dbo.DimDate (
    DateKey      INT          NOT NULL CONSTRAINT PK_DimDate PRIMARY KEY,  -- YYYYMMDD smart key
    FullDate     DATE         NULL,
    DayOfMonth   TINYINT      NULL,
    DayName      VARCHAR(10)  NOT NULL,
    MonthNumber  TINYINT      NULL,
    MonthName    VARCHAR(10)  NOT NULL,
    MonthShort   CHAR(3)      NOT NULL,
    YearMonth    CHAR(7)      NOT NULL,
    [Quarter]    TINYINT      NULL,
    QuarterName  VARCHAR(7)   NOT NULL,
    [Year]       SMALLINT     NULL,
    IsMonthEnd   BIT          NOT NULL,
    IsWeekend    BIT          NOT NULL
);
GO

/* ---------- DimCustomer: SCD Type 2 (CreditLimit, MaritalStatus),
              Type 1 (Education corrections), Type 0 (Gender) ---------- */
CREATE TABLE dbo.DimCustomer (
    CustomerKey     INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_DimCustomer PRIMARY KEY,
    CustomerID      VARCHAR(20)   NOT NULL,          -- natural/business key
    Gender          VARCHAR(10)   NOT NULL,          -- Type 0
    Education       VARCHAR(20)   NOT NULL,          -- Type 1
    MaritalStatus   VARCHAR(10)   NOT NULL,          -- Type 2
    Age             TINYINT       NULL,
    AgeBand         VARCHAR(10)   NOT NULL,
    CreditLimit     DECIMAL(12,2) NULL,              -- Type 2
    CreditLimitBand VARCHAR(15)   NOT NULL,
    EffectiveFrom   DATE          NOT NULL,
    EffectiveTo     DATE          NOT NULL CONSTRAINT DF_DimCustomer_To DEFAULT ('9999-12-31'),
    IsCurrent       BIT           NOT NULL CONSTRAINT DF_DimCustomer_Cur DEFAULT (1)
);
CREATE INDEX IX_DimCustomer_BK ON dbo.DimCustomer (CustomerID, IsCurrent) INCLUDE (EffectiveFrom, EffectiveTo);
GO

/* ---------- DimRepaymentStatus: static reference (UCI data dictionary) ---------- */
CREATE TABLE dbo.DimRepaymentStatus (
    RepaymentStatusKey INT          NOT NULL CONSTRAINT PK_DimRepaymentStatus PRIMARY KEY,
    StatusCode         SMALLINT     NULL,
    StatusDescription  VARCHAR(40)  NOT NULL,
    StatusGroup        VARCHAR(30)  NOT NULL,
    IsDelinquent       BIT          NOT NULL
);
GO

/* ---------- FactMonthlyStatement: periodic snapshot ----------
   BillAmount        SEMI-ADDITIVE  (a balance: sum across customers, NOT across months)
   CreditLimitAmount SEMI-ADDITIVE  (snapshot of the limit in force that month)
   PaymentAmount     ADDITIVE       (a flow: sums across all dimensions)
   StatementCount    ADDITIVE       (always 1, makes counts trivial)
   IsDelinquent      ADDITIVE       (0/1 flag: SUM = number of delinquent statements)
   MonthsPastDue     NON-ADDITIVE   (use MAX / AVG, never SUM)
   Utilisation is NON-ADDITIVE and is derived in queries as SUM(Bill)/SUM(Limit). */
CREATE TABLE dbo.FactMonthlyStatement (
    StatementFactID    BIGINT IDENTITY(1,1) NOT NULL CONSTRAINT PK_FactMonthlyStatement PRIMARY KEY,
    DateKey            INT           NOT NULL CONSTRAINT FK_FMS_Date     REFERENCES dbo.DimDate(DateKey),
    CustomerKey        INT           NOT NULL CONSTRAINT FK_FMS_Customer REFERENCES dbo.DimCustomer(CustomerKey),
    RepaymentStatusKey INT           NOT NULL CONSTRAINT FK_FMS_Status   REFERENCES dbo.DimRepaymentStatus(RepaymentStatusKey),
    BillAmount         DECIMAL(14,2) NOT NULL,
    PaymentAmount      DECIMAL(14,2) NOT NULL,
    CreditLimitAmount  DECIMAL(12,2) NULL,
    MonthsPastDue      TINYINT       NOT NULL,
    IsDelinquent       BIT           NOT NULL,
    IsCreditBalance    BIT           NOT NULL,
    StatementCount     TINYINT       NOT NULL CONSTRAINT DF_FMS_Count DEFAULT (1),
    CONSTRAINT UQ_FMS_Grain UNIQUE (CustomerKey, DateKey)   -- enforces the declared grain
);
CREATE INDEX IX_FMS_Date   ON dbo.FactMonthlyStatement (DateKey);
CREATE INDEX IX_FMS_Status ON dbo.FactMonthlyStatement (RepaymentStatusKey);
GO

/* ---------- FactCreditOutcome: one row per customer per observation ---------- */
CREATE TABLE dbo.FactCreditOutcome (
    ObservationDateKey INT           NOT NULL CONSTRAINT FK_FCO_Date     REFERENCES dbo.DimDate(DateKey),
    CustomerKey        INT           NOT NULL CONSTRAINT FK_FCO_Customer REFERENCES dbo.DimCustomer(CustomerKey),
    DefaultFlag        BIT           NOT NULL,     -- additive as count; AVG = default rate
    LatestBillAmount   DECIMAL(14,2) NOT NULL,     -- semi-additive
    CreditLimitAmount  DECIMAL(12,2) NULL,         -- semi-additive
    MaxMonthsPastDue6M TINYINT       NOT NULL,     -- non-additive
    DelinquentMonths6M TINYINT       NOT NULL,     -- additive
    TotalPayment6M     DECIMAL(14,2) NOT NULL,     -- additive
    CustomerCount      TINYINT       NOT NULL CONSTRAINT DF_FCO_Count DEFAULT (1),
    CONSTRAINT PK_FactCreditOutcome PRIMARY KEY (ObservationDateKey, CustomerKey)
);
GO

/* ---------- ETL audit log ---------- */
CREATE TABLE dbo.EtlAuditLog (
    AuditID      INT IDENTITY(1,1) CONSTRAINT PK_EtlAuditLog PRIMARY KEY,
    RunTime      DATETIME2(0) NOT NULL DEFAULT SYSDATETIME(),
    Step         VARCHAR(100) NOT NULL,
    RowsAffected INT          NULL,
    [Status]     VARCHAR(10)  NOT NULL
);
GO

/* ---------- Unknown members (key -1) so fact lookups never fail ---------- */
INSERT dbo.DimDate VALUES (-1, NULL, NULL, 'Unknown', NULL, 'Unknown', 'Unk', 'Unknown', NULL, 'Unknown', NULL, 0, 0);
INSERT dbo.DimRepaymentStatus VALUES (-1, NULL, 'Unknown', 'Unknown', 0);
SET IDENTITY_INSERT dbo.DimCustomer ON;
INSERT dbo.DimCustomer (CustomerKey, CustomerID, Gender, Education, MaritalStatus, Age, AgeBand,
                        CreditLimit, CreditLimitBand, EffectiveFrom, EffectiveTo, IsCurrent)
VALUES (-1, 'UNKNOWN', 'Unknown', 'Unknown', 'Unknown', NULL, 'Unknown', NULL, 'Unknown', '1900-01-01', '9999-12-31', 1);
SET IDENTITY_INSERT dbo.DimCustomer OFF;
GO
