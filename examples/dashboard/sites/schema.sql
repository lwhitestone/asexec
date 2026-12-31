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
