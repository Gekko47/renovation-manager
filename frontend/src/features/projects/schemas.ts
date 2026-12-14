import { z } from "zod";

export const roleSchema = z.enum(["owner", "editor", "builder", "viewer"]);

const decimalString = z
  .string()
  .regex(/^\d+(\.\d+)?$/, "Enter a decimal number, for example 23 or 23.5.")
  .optional()
  .or(z.literal(""));

export const createProjectSchema = z.object({
  name: z.string().trim().min(1, "Enter a project name."),
  description: z.string().optional(),
  address: z.string().optional(),
  currency: z
    .string()
    .trim()
    .regex(/^[A-Za-z]{3}$/, "Enter a three-letter currency code, for example EUR.")
    .optional()
    .or(z.literal("")),
  // "" is the empty <select> option; forms map it to undefined before sending.
  price_basis: z.union([z.enum(["inclusive", "exclusive"]), z.literal("")]).optional(),
  default_tax_rate: decimalString,
  timezone: z.string().trim().optional(),
});
export type CreateProjectValues = z.infer<typeof createProjectSchema>;

export const updateProjectSchema = createProjectSchema;
export type UpdateProjectValues = CreateProjectValues;

function flagRules(
  values: {
    role: string;
    can_approve?: boolean;
    can_view_prices?: boolean;
    can_view_budget?: boolean;
    can_view_orders?: boolean;
  },
  ctx: z.RefinementCtx,
) {
  if (values.can_approve && values.role !== "editor") {
    ctx.addIssue({
      code: "custom",
      message: "Can approve decisions is only available for the editor role.",
      path: ["can_approve"],
    });
  }
  const viewFlags = [
    ["can_view_prices", values.can_view_prices],
    ["can_view_budget", values.can_view_budget],
    ["can_view_orders", values.can_view_orders],
  ] as const;
  for (const [field, enabled] of viewFlags) {
    if (enabled && values.role !== "builder" && values.role !== "viewer") {
      ctx.addIssue({
        code: "custom",
        message: "View prices, budget and orders flags are only available for builder and viewer roles.",
        path: [field],
      });
    }
  }
}

export const inviteSchema = z
  .object({
    email: z.string().trim().email("Enter a valid email address."),
    role: roleSchema,
    can_approve: z.boolean().optional(),
    can_view_prices: z.boolean().optional(),
    can_view_budget: z.boolean().optional(),
    can_view_orders: z.boolean().optional(),
    membership_expires_at: z.string().optional(),
  })
  .superRefine(flagRules);
export type InviteValues = z.infer<typeof inviteSchema>;

export const changeMemberSchema = z
  .object({
    role: roleSchema,
    can_approve: z.boolean().optional(),
    can_view_prices: z.boolean().optional(),
    can_view_budget: z.boolean().optional(),
    can_view_orders: z.boolean().optional(),
    expires_at: z.string().optional(),
  })
  .superRefine(flagRules);
export type ChangeMemberValues = z.infer<typeof changeMemberSchema>;

/** New-account accept: display name + password required. Logged-in accept submits {} instead. */
export const acceptInvitationSchema = z
  .object({
    display_name: z.string().trim().optional(),
    password: z.string().optional(),
  })
  .superRefine((values, ctx) => {
    if (values.password && values.password.length < 12) {
      ctx.addIssue({
        code: "custom",
        message: "Use at least 12 characters for your password.",
        path: ["password"],
      });
    }
    if (values.password && !values.display_name) {
      ctx.addIssue({
        code: "custom",
        message: "Enter your display name.",
        path: ["display_name"],
      });
    }
    if (values.display_name && !values.password) {
      ctx.addIssue({
        code: "custom",
        message: "Enter a password for your new account.",
        path: ["password"],
      });
    }
  });
export type AcceptInvitationValues = z.infer<typeof acceptInvitationSchema>;

/** Schema used when the visitor is creating a new account via the invitation. */
export const acceptNewAccountSchema = z.object({
  display_name: z.string().trim().min(1, "Enter your display name."),
  password: z.string().min(12, "Use at least 12 characters for your password."),
});
export type AcceptNewAccountValues = z.infer<typeof acceptNewAccountSchema>;
