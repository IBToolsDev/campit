// This source code is freely given for the sake of the gospel (Matthew 10:8)
// and is licensed under MIT No Attribution (MIT-0).

/** The part of html5-qrcode that the gate uses. Frappe brings the file and loads it for its own scanner too. */
export interface Scanner {
	isScanning: boolean;
	start(
		camera: { facingMode: string },
		options: { fps: number; qrbox: number },
		onRead: (text: string) => void,
		onNothing: () => void,
	): Promise<unknown>;
	stop(): Promise<void>;
}
type ScannerClass = new (elementId: string) => Scanner;

const FILE = "/assets/frappe/node_modules/html5-qrcode/html5-qrcode.min.js";

declare global {
	interface Window {
		Html5Qrcode?: ScannerClass;
	}
}

/** The scanner, from the server the first time somebody scans. */
export function loadScanner(): Promise<ScannerClass> {
	return new Promise((resolve, reject) => {
		if (window.Html5Qrcode) return resolve(window.Html5Qrcode);
		const script = document.createElement("script");
		script.src = FILE;
		script.onload = () => resolve(window.Html5Qrcode!);
		script.onerror = reject;
		document.head.append(script);
	});
}
