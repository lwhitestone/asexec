CREATE TABLE `register_audit` (
	`run` text NOT NULL,
	`seq` integer NOT NULL,
	`event` text NOT NULL,
	PRIMARY KEY(`run`, `seq`)
);
CREATE TABLE `directory_keys` (
	`owner` text NOT NULL,
	`revision` integer NOT NULL,
	`public_key` text NOT NULL,
	`name` text NOT NULL,
	`title` text NOT NULL,
	`at` text NOT NULL,
	PRIMARY KEY(`owner`, `revision`)
);
--> statement-breakpoint
CREATE UNIQUE INDEX `directory_keys_public_key_unique` ON `directory_keys` (`public_key`);
CREATE TABLE `workflow_sync` (
	`id` text PRIMARY KEY NOT NULL,
	`value` text NOT NULL
);
--> statement-breakpoint
CREATE TABLE `workflow_jobs` (
	`id` text PRIMARY KEY NOT NULL,
	`actor` text NOT NULL,
	`at` integer NOT NULL,
	`action` text NOT NULL,
	`result` text
);
