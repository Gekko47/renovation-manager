import { z } from "zod";

/** The same limits as the server, which also refuses common and leaked ones. */
export const passwordRule = z
  .string()
  .min(12, "Use at least 12 characters.")
  .max(30, "Use at most 30 characters.");
export const PASSWORD_HINT = "12 to 30 characters. A few random words work well.";

/** New password + confirmation, shared by every form that sets a password. */
export const newPasswordShape = {
  new_password: passwordRule,
  confirm_password: z.string().min(1, "Confirm your new password."),
};

export const passwordsMatch: [
  (values: { new_password: string; confirm_password: string }) => boolean,
  { message: string; path: string[] },
] = [
  (values) => values.new_password === values.confirm_password,
  { message: "Passwords do not match.", path: ["confirm_password"] },
];
