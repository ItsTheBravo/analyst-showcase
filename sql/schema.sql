-- Synthetic field-sales schema. Reps visit stores; a completed visit can include an audit of the core range.
-- Written to the subset of SQL that both SQL Server and SQLite accept, so the same file runs in the tests.

CREATE TABLE reps (
    rep_id        VARCHAR(8)  NOT NULL PRIMARY KEY,
    team          VARCHAR(12) NOT NULL              -- 'pilot' or 'comparison'
);

CREATE TABLE stores (
    store_id      VARCHAR(8)  NOT NULL PRIMARY KEY,
    store_format  VARCHAR(8)  NOT NULL,             -- 'small' or 'large'
    region        VARCHAR(8)  NOT NULL,
    rep_id        VARCHAR(8)  NOT NULL REFERENCES reps (rep_id)
);

CREATE TABLE visits (
    visit_id      INT         NOT NULL PRIMARY KEY,
    store_id      VARCHAR(8)  NOT NULL REFERENCES stores (store_id),
    rep_id        VARCHAR(8)  NOT NULL REFERENCES reps (rep_id),
    week_no       INT         NOT NULL,             -- week of the year: lets the queries avoid dialect date functions
    visit_date    DATE        NOT NULL,
    status        VARCHAR(12) NOT NULL              -- 'Complete', 'Incomplete' or 'Not Made'
);

CREATE TABLE audit_lines (
    visit_id      INT         NOT NULL REFERENCES visits (visit_id),
    product_id    VARCHAR(6)  NOT NULL,
    in_stock      INT         NOT NULL,             -- 1 if the product was on the shelf, else 0
    PRIMARY KEY (visit_id, product_id)
);
