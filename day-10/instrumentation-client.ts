window.addEventListener("error", (event) => {
  console.error("Global error event:", event.message);
});

window.addEventListener("unhandledrejection", (event) => {
  console.error("Unhandled promise rejection:", event.reason);
});

export function onRouterTransitionStart(url: string, navigationType: "push" | "replace" | "traverse") {
  console.info(`Navigation (${navigationType}) to ${url}`);
}
