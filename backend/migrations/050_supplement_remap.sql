ALTER TABLE contact_scans
    ADD COLUMN map_generation integer NOT NULL DEFAULT 1,
    ADD COLUMN remap_job_id bigint UNIQUE REFERENCES jobs;

ALTER TABLE retake_proofs
    ADD COLUMN generation integer NOT NULL DEFAULT 1,
    DROP CONSTRAINT retake_proofs_scan_id_cluster_no_fkey;

ALTER TABLE flash_assignments
    ADD COLUMN generation integer NOT NULL DEFAULT 1,
    DROP CONSTRAINT flash_assignments_scan_id_cluster_no_fkey,
    DROP CONSTRAINT flash_assignments_pkey;

ALTER TABLE flash_clusters
    ADD COLUMN generation integer NOT NULL DEFAULT 1,
    DROP CONSTRAINT flash_clusters_pkey,
    ADD PRIMARY KEY (scan_id, generation, cluster_no);

ALTER TABLE flash_assignments
    ADD PRIMARY KEY (scan_id, generation, position),
    ADD FOREIGN KEY (scan_id, generation, cluster_no) REFERENCES flash_clusters;

ALTER TABLE retake_proofs
    ADD FOREIGN KEY (scan_id, generation, cluster_no) REFERENCES flash_clusters;

CREATE TABLE scan_supplements (
    scan_id bigint NOT NULL REFERENCES contact_scans,
    code text NOT NULL,
    digest text NOT NULL,
    point_count integer NOT NULL CHECK (point_count >= 1),
    first_position integer NOT NULL CHECK (first_position >= 1),
    job_id bigint NOT NULL REFERENCES jobs,
    recorder bigint NOT NULL REFERENCES users,
    recorded_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (scan_id, code)
);

CREATE TABLE proof_carries (
    proof_code text NOT NULL,
    scan_id bigint NOT NULL,
    to_generation integer NOT NULL,
    to_cluster_no integer NOT NULL,
    carried_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (proof_code, scan_id, to_generation),
    FOREIGN KEY (proof_code, scan_id) REFERENCES retake_proofs (code, scan_id),
    FOREIGN KEY (scan_id, to_generation, to_cluster_no) REFERENCES flash_clusters
);
