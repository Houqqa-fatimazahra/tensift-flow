import { cx } from "../cx.js";
import "./Kbd.css";

/** Touche de clavier (raccourcis du présentateur). Masquée sur les écrans tactiles. */
export default function Kbd({ children, className }) {
  return <kbd className={cx("ui-kbd", className)}>{children}</kbd>;
}
