-- DeadLink Detective database schema (SQLite), generated from app/models.py.
-- You normally do not need to run this file: the API creates the tables on start-up and
-- app/migrations.py adds the columns introduced after the MVP to an existing deadlink.db.

CREATE TABLE scans (
	scan_id INTEGER NOT NULL, 
	submitted_url VARCHAR(2048) NOT NULL, 
	scan_date DATETIME NOT NULL, 
	total_links INTEGER NOT NULL, 
	working_count INTEGER NOT NULL, 
	redirected_count INTEGER NOT NULL, 
	broken_count INTEGER NOT NULL, 
	inaccessible_count INTEGER NOT NULL, 
	unknown_count INTEGER NOT NULL, 
	crawl_depth INTEGER NOT NULL, 
	max_pages INTEGER NOT NULL, 
	pages_discovered INTEGER NOT NULL, 
	pages_scanned INTEGER NOT NULL, 
	images_checked INTEGER NOT NULL, 
	broken_images INTEGER NOT NULL, 
	anchors_checked INTEGER NOT NULL, 
	broken_anchors INTEGER NOT NULL, 
	PRIMARY KEY (scan_id)
);

CREATE TABLE link_results (
	result_id INTEGER NOT NULL, 
	scan_id INTEGER NOT NULL, 
	url VARCHAR(4096) NOT NULL, 
	link_type VARCHAR(16) NOT NULL, 
	http_status INTEGER, 
	classification VARCHAR(20) NOT NULL, 
	final_url VARCHAR(4096), 
	error_message TEXT, 
	resource_type VARCHAR(10) DEFAULT 'Link' NOT NULL, 
	source_page VARCHAR(4096), 
	redirect_chain JSON, 
	redirect_loop BOOLEAN DEFAULT '0' NOT NULL, 
	PRIMARY KEY (result_id), 
	FOREIGN KEY(scan_id) REFERENCES scans (scan_id) ON DELETE CASCADE
);

CREATE INDEX ix_link_results_scan_id ON link_results (scan_id);
