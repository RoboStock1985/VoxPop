/**
 * Completion feedback: a Chrome Notification, shown only while the window is
 * hidden. The in-app toast comes from the engine's own `notice` event, so
 * nothing is shown twice and no modal interrupts the owner. There is no
 * jingle and no pixel favicon (SPEC §18.2); the notification uses the app
 * icon the page already declares.
 */

export interface DesktopNotice {
  title: string;
  body?: string;
  /** Notifications with the same tag replace each other. */
  tag?: string;
  /** Runs when the owner clicks the notification (the window is focused first). */
  onClick?: () => void;
}

export function notificationsSupported(): boolean {
  return 'Notification' in window;
}

/** Ask once, from a click (Chrome only shows the prompt for a user gesture). */
export function requestNotificationPermission(): Promise<NotificationPermission> {
  if (!notificationsSupported()) return Promise.resolve('denied');
  if (Notification.permission !== 'default') return Promise.resolve(Notification.permission);
  return Notification.requestPermission();
}

/** Show a desktop notification if the window is hidden and permission is granted. */
export function notifyDesktop(notice: DesktopNotice): void {
  if (!document.hidden || !notificationsSupported() || Notification.permission !== 'granted') return;
  try {
    const options: NotificationOptions = { icon: '/voxpop-small.svg' };
    if (notice.body !== undefined) options.body = notice.body;
    if (notice.tag !== undefined) options.tag = notice.tag;
    const n = new Notification(notice.title, options);
    n.onclick = () => {
      window.focus();
      notice.onClick?.();
      n.close();
    };
  } catch (err) {
    console.warn('VoxPop: desktop notification failed', err);
  }
}
