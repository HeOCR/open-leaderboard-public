// Limits (mirror space/config.py). Eval's rules: 20 MB per upload, 3 uploads a day per submitter.
export const MAX_UPLOAD_BYTES = 20 * 1024 * 1024;
export const MAX_BODY_EXTRA = 256 * 1024;           // form fields on top of the files
export const PER_IP_ACCEPTED_PER_DAY = 3;
export const PER_IP_ATTEMPTS_PER_HOUR = 20;
export const GLOBAL_ACCEPTED_PER_DAY = 100;
export const QUEUE_MAX = 20;                         // uploads waiting for the scoring job
export const RETENTION_DAYS = 30;                    // hashed IPs
export const NAME_MAX = 80, VERSION_MAX = 40, SETTINGS_MAX = 500, CONTACT_MAX = 200, BY_MAX = 80;
export const TYPES = ["open", "free-closed", "paid"];
export const RUNS = ["local", "cloud"];
export const TRAINED = ["no", "yes", "unknown"];
