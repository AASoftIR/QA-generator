const canvas = document.getElementById("matrix-bg");
const ctx = canvas.getContext("2d");

let width = (canvas.width = window.innerWidth);
let height = (canvas.height = window.innerHeight);

const columns = Math.floor(width / 20);
const drops = [];

for (let i = 0; i < columns; i++) {
	drops[i] = 1;
}

function draw() {
	ctx.fillStyle = "rgba(0, 0, 0, 0.05)";
	ctx.fillRect(0, 0, width, height);

	ctx.fillStyle = "#0070f3"; // Vercel Blue
	ctx.font = "15px monospace";

	for (let i = 0; i < drops.length; i++) {
		const text = String.fromCharCode(Math.random() * 128);
		const x = i * 20;
		const y = drops[i] * 20;

		// Randomly draw characters to create the matrix effect
		if (Math.random() > 0.975) {
			ctx.fillText(text, x, y);
		} else {
			// Draw simple lines for a cleaner look sometimes
			ctx.fillRect(x, y, 2, 15);
		}

		if (y > height && Math.random() > 0.975) {
			drops[i] = 0;
		}

		drops[i]++;
	}
}

window.addEventListener("resize", () => {
	width = canvas.width = window.innerWidth;
	height = canvas.height = window.innerHeight;
});

setInterval(draw, 33);
