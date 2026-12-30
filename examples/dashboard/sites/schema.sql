CREATE TABLE `register_audit` (
	`run` text NOT NULL,
	`seq` integer NOT NULL,
	`event` text NOT NULL,
	PRIMARY KEY(`run`, `seq`)
);
