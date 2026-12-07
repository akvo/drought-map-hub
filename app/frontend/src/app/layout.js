import "./globals.css";
import dynamic from "next/dynamic";
import { AntdRegistry } from "@ant-design/nextjs-registry";
import { ConfigProvider } from "antd";
import { AppContextProvider } from "@/context";
import { inter, roboto, robotoMono } from "./fonts";
import classNames from "classnames";
import { Footer } from "@/components";
import { APP_SETTINGS } from "@/static/config";
import { getAppConfig, resolveTheme } from "@/lib";
import antTheme from "@/static/ant-theme";

export async function generateMetadata() {
  const appConfig = await getAppConfig();
  return {
    title: appConfig?.name || APP_SETTINGS.title,
    description: appConfig?.about || APP_SETTINGS.about,
  };
}

const DynamicScript = dynamic(() => import("@/components/DynamicScript"), {
  ssr: false,
});

export default async function RootLayout({ children }) {
  const appConfig = await getAppConfig();
  // DIH-9: resolve the operator's chosen theme (by name) to its colour set,
  // then expose it to both the Ant theme and the `bg-primary` /
  // `text-primary-foreground` / `bg-primary-active` Tailwind classes.
  const theme = resolveTheme(appConfig?.theme);
  return (
    <html lang="en">
      <body
        style={{
          "--primary-color": theme.background,
          "--primary-foreground": theme.foreground,
          "--primary-active": theme.active,
          // DIH-10: the v2 design needs a fuller brand ramp. Derive it from the
          // wizard-chosen --primary-color so any theme recolours the whole UI
          // (no per-preset ramp to maintain). Defined on <body> next to
          // --primary-color so descendants resolve them against the live value.
          "--primary-dark":
            "color-mix(in srgb, var(--primary-color) 55%, #000)",
          "--primary-muted":
            "color-mix(in srgb, var(--primary-color) 82%, #000)",
          "--primary-light":
            "color-mix(in srgb, var(--primary-color) 58%, #fff)",
          "--primary-tint":
            "color-mix(in srgb, var(--primary-color) 10%, #fff)",
          "--primary-100": "color-mix(in srgb, var(--primary-color) 25%, #fff)",
        }}
        className={classNames(
          "antialiased",
          inter.variable,
          roboto.variable,
          robotoMono.variable,
        )}
      >
        <AppContextProvider appConfig={appConfig}>
          <AntdRegistry>
            <ConfigProvider theme={antTheme(theme)}>
              {children}
              <Footer appName={appConfig?.name || APP_SETTINGS.title} />
            </ConfigProvider>
          </AntdRegistry>
          <div suppressHydrationWarning>
            <DynamicScript />
          </div>
        </AppContextProvider>
      </body>
    </html>
  );
}
