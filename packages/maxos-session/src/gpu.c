// SPDX-License-Identifier: GPL-3.0-or-later
/* Prints "VERSION<tab>RENDERER<tab>SPEED" of the first graphics card that can draw
 * OpenGL ES, for example "3.2<tab>AMD Radeon RX 7600<tab>21500". SPEED is how many
 * million points of blurred glass the card really draws in a second; 0 means that the
 * processor draws. Prints nothing when there is no such card. */
#include <EGL/egl.h>
#include <EGL/eglext.h>
#include <GLES2/gl2.h>
#include <fcntl.h>
#include <gbm.h>
#include <stdio.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#define WIDTH 1920
#define HEIGHT 1080

static double now(void)
{
	struct timespec t;
	clock_gettime(CLOCK_MONOTONIC, &t);
	return t.tv_sec + t.tv_nsec / 1e9;
}

static GLuint compile(GLenum kind, const char *source)
{
	GLint good = 0;
	GLuint shader = glCreateShader(kind);
	glShaderSource(shader, 1, &source, NULL);
	glCompileShader(shader);
	glGetShaderiv(shader, GL_COMPILE_STATUS, &good);
	return good ? shader : 0;
}

/* The work the glass effect does for every point: eight looks into a picture. Cards save
 * power until they have work, so it goes on for a moment and the best round counts. */
static int speed(void)
{
	static const char *vertex = "attribute vec2 p; varying vec2 v; void main() { v = p * 0.5 + 0.5; gl_Position = vec4(p, 0.0, 1.0); }";
	static const char *fragment =
		"precision mediump float; varying vec2 v; uniform sampler2D t; uniform vec2 h;"
		"void main() { vec4 s = texture2D(t, v + vec2(-h.x * 2.0, 0.0)) + texture2D(t, v + vec2(0.0, h.y * 2.0))"
		" + texture2D(t, v + vec2(h.x * 2.0, 0.0)) + texture2D(t, v + vec2(0.0, -h.y * 2.0));"
		"s += (texture2D(t, v + vec2(-h.x, h.y)) + texture2D(t, v + h) + texture2D(t, v + vec2(h.x, -h.y)) + texture2D(t, v - h)) * 2.0;"
		"gl_FragColor = s / 12.0; }";
	static const GLfloat corners[] = { -1, -1, 3, -1, -1, 3 };
	GLuint pictures[2], frames[2], program = glCreateProgram();
	GLuint a = compile(GL_VERTEX_SHADER, vertex), b = compile(GL_FRAGMENT_SHADER, fragment);
	GLint linked = 0;
	double begin, best = 0;
	int turn = 0;

	if (!a || !b)
		return 0;
	glAttachShader(program, a);
	glAttachShader(program, b);
	glBindAttribLocation(program, 0, "p");
	glLinkProgram(program);
	glGetProgramiv(program, GL_LINK_STATUS, &linked);
	if (!linked)
		return 0;
	glGenTextures(2, pictures);
	glGenFramebuffers(2, frames);
	for (int i = 0; i < 2; i++) {
		glBindTexture(GL_TEXTURE_2D, pictures[i]);
		glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, WIDTH, HEIGHT, 0, GL_RGBA, GL_UNSIGNED_BYTE, NULL);
		glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR);
		glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
		glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
		glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
		glBindFramebuffer(GL_FRAMEBUFFER, frames[i]);
		glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, pictures[i], 0);
		if (glCheckFramebufferStatus(GL_FRAMEBUFFER) != GL_FRAMEBUFFER_COMPLETE)
			return 0;
		glClearColor(0.2f, 0.4f, 0.8f, 1);
		glClear(GL_COLOR_BUFFER_BIT);
	}
	glUseProgram(program);
	glUniform2f(glGetUniformLocation(program, "h"), 0.5f / WIDTH, 0.5f / HEIGHT);
	glViewport(0, 0, WIDTH, HEIGHT);
	glEnableVertexAttribArray(0);
	glVertexAttribPointer(0, 2, GL_FLOAT, GL_FALSE, 0, corners);
	glFinish();
	begin = now();
	for (int amount = 1; now() - begin < 0.15;) {
		double start = now(), took;
		for (int i = 0; i < amount; i++, turn ^= 1) {
			glBindFramebuffer(GL_FRAMEBUFFER, frames[turn]);
			glBindTexture(GL_TEXTURE_2D, pictures[turn ^ 1]);
			glDrawArrays(GL_TRIANGLES, 0, 3);
		}
		glFinish();
		took = now() - start;
		if (took > 0 && amount * (WIDTH * HEIGHT / 1e6) / took > best)
			best = amount * (WIDTH * HEIGHT / 1e6) / took;
		/* Rounds of about 10 ms: long enough to measure, short enough for slow cards */
		if (took < 0.005 && amount < 256)
			amount *= 2;
	}
	return glGetError() == GL_NO_ERROR ? (int)best : 0;
}

static int probe(const char *path)
{
	int fd = open(path, O_RDWR | O_CLOEXEC);
	if (fd < 0)
		return 0;
	struct gbm_device *gbm = gbm_create_device(fd);
	EGLDisplay display = gbm ? eglGetPlatformDisplay(EGL_PLATFORM_GBM_KHR, gbm, NULL) : EGL_NO_DISPLAY;
	if (display != EGL_NO_DISPLAY && eglInitialize(display, NULL, NULL) && eglBindAPI(EGL_OPENGL_ES_API)) {
		const EGLint wanted[] = { EGL_CONTEXT_CLIENT_VERSION, 2, EGL_NONE };
		EGLContext context = eglCreateContext(display, EGL_NO_CONFIG_KHR, EGL_NO_CONTEXT, wanted);
		if (context != EGL_NO_CONTEXT && eglMakeCurrent(display, EGL_NO_SURFACE, EGL_NO_SURFACE, context)) {
			int major = 0, minor = 0;
			const char *version = (const char *)glGetString(GL_VERSION);
			const char *renderer = (const char *)glGetString(GL_RENDERER);
			if (version && renderer && sscanf(version, "OpenGL ES %d.%d", &major, &minor) == 2) {
				int software = strstr(renderer, "llvmpipe") || strstr(renderer, "softpipe") || strstr(renderer, "swrast");
				printf("%d.%d\t%s\t%d\n", major, minor, renderer, software ? 0 : speed());
				return 1;
			}
		}
	}
	/* The process ends now; taking everything apart would only cost time */
	return 0;
}

/* The card the firmware started with is the one the desktop draws with */
static int first(int number)
{
	char path[64];
	int boot = 0;
	snprintf(path, sizeof path, "/sys/class/drm/renderD%d/device/boot_vga", number);
	FILE *file = fopen(path, "r");
	if (file) {
		boot = fgetc(file) == '1';
		fclose(file);
	}
	return boot;
}

int main(void)
{
	char path[32];
	for (int wanted = 1; wanted >= 0; wanted--) {
		for (int i = 128; i < 136; i++) {
			snprintf(path, sizeof path, "/dev/dri/renderD%d", i);
			if (access(path, F_OK) == 0 && first(i) == wanted && probe(path)) {
				fflush(stdout);
				_exit(0);
			}
		}
	}
	_exit(1);
}
