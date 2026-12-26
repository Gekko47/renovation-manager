import { z } from "zod";

/** New password + confirmation, shared by every form that sets a password. */
export const newPasswordShape = {
  new_password: z.string().min(12, "Use at least 12 characters."),
  confirm_password: z.string().min(1, "Confirm your new password."),
};

export const passwordsMatch: [
  (values: { new_password: string; confirm_password: string }) => boolean,
  { message: string; path: string[] },
] = [
  (values) => values.new_password === values.confirm_password,
  { message: "Passwords do not match.", path: ["confirm_password"] },
];
