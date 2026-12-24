import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { authApi } from "../../api/modules/auth";
import LoginPage from ".";

const navigate = vi.fn();

vi.mock("react-i18next", () => ({
  useTranslation: () => ({
    t: (key: string) => key,
    i18n: {
      language: "zh",
      resolvedLanguage: "zh",
      changeLanguage: vi.fn(),
    },
  }),
}));

vi.mock("react-router-dom", () => ({
  useNavigate: () => navigate,
  useSearchParams: () => [new URLSearchParams()],
}));

vi.mock("../../api/modules/auth", () => ({
  authApi: {
    getStatus: vi.fn(),
    login: vi.fn(),
    register: vi.fn(),
  },
}));

vi.mock("../../contexts/ThemeContext", () => ({
  useTheme: () => ({ isDark: false }),
}));

vi.mock("../../hooks/useAppMessage", () => ({
  useAppMessage: () => ({
    message: {
      error: vi.fn(),
      info: vi.fn(),
      success: vi.fn(),
    },
  }),
}));

describe("LoginPage (Dr.Claw 2.0 medical split-screen)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
  });

  it("renders Dr.Claw medical split-screen login and logs in directly", async () => {
    vi.mocked(authApi.getStatus).mockResolvedValue({
      enabled: true,
      has_users: true,
      mode: "hub",
    });
    vi.mocked(authApi.login).mockResolvedValue({
      token: "hub-token",
      username: "dr_chief",
    });

    render(<LoginPage />);

    expect(document.title).toBe("Dr.Claw Console");
    expect(screen.getByLabelText("Dr.Claw")).toBeInTheDocument();
    expect(screen.getByText("赋能每一位医生")).toBeInTheDocument();

    fireEvent.change(screen.getByPlaceholderText("login.usernamePlaceholder"), {
      target: { value: "dr_chief" },
    });
    fireEvent.change(screen.getByPlaceholderText("login.passwordPlaceholder"), {
      target: { value: "password123" },
    });
    fireEvent.click(screen.getByRole("button", { name: "登 录" }));

    await waitFor(() =>
      expect(authApi.login).toHaveBeenCalledWith("dr_chief", "password123"),
    );
    expect(localStorage.getItem("drclaw_auth_token")).toBe("hub-token");
    expect(navigate).toHaveBeenCalledWith("/chat", { replace: true });
  });

  it("supports Hub invite-code registration flow", async () => {
    vi.mocked(authApi.getStatus).mockResolvedValue({
      enabled: true,
      has_users: true,
      mode: "hub",
      registration_enabled: true,
      registration_mode: "invite",
    });
    vi.mocked(authApi.register).mockResolvedValue({
      token: "new-doc-token",
      username: "dr_zhang",
    });

    render(<LoginPage />);

    const toggleBtn = await screen.findByRole("button", {
      name: "login.createAccount",
    });
    fireEvent.click(toggleBtn);

    fireEvent.change(screen.getByPlaceholderText("login.usernamePlaceholder"), {
      target: { value: "dr_zhang" },
    });
    fireEvent.change(screen.getByPlaceholderText("login.passwordPlaceholder"), {
      target: { value: "docpass123" },
    });
    fireEvent.change(screen.getByPlaceholderText("login.invitationCode"), {
      target: { value: "INV-2026" },
    });
    fireEvent.click(screen.getByRole("button", { name: "login.register" }));

    await waitFor(() =>
      expect(authApi.register).toHaveBeenCalledWith(
        "dr_zhang",
        "docpass123",
        "INV-2026",
      ),
    );
    expect(localStorage.getItem("drclaw_auth_token")).toBe("new-doc-token");
  });
});
