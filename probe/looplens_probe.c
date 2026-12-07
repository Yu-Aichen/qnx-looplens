/* Diagnostic only: no robot/device access, no priority or clock changes. */
#define _POSIX_C_SOURCE 200809L
#include <errno.h>
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/utsname.h>
#include <sys/neutrino.h>
#include <time.h>

#define NS UINT64_C(1000000000)

struct sample {
    uint64_t release;
    uint64_t wake;
    uint64_t finish;
};

static int parse(const char *s, uint64_t min, uint64_t max, uint64_t *out) {
    char *end;
    unsigned long long n;
    if (!*s || s[strspn(s, "0123456789")] != '\0') return -1;
    errno = 0;
    n = strtoull(s, &end, 10);
    if (errno || *end || n < min || n > max) return -1;
    *out = (uint64_t)n;
    return 0;
}

static uint64_t to_ns(struct timespec t) {
    return (uint64_t)t.tv_sec * NS + (uint64_t)t.tv_nsec;
}

static int now(uint64_t *out) {
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC, &t) != 0) return -1;
    *out = to_ns(t);
    return 0;
}

int main(int argc, char **argv) {
    uint64_t us, count, iterations, release, period;
    struct utsname os;
    struct timespec resolution;
    struct _clockperiod tick = {0};
    if (argc != 4 || parse(argv[1], 1, 1000000, &us)
            || parse(argv[2], 1, 100000, &count)
            || parse(argv[3], 0, 1000000, &iterations)) {
        fprintf(stderr, "usage: looplens_probe period_us[1..1000000] samples[1..100000] work_iterations[0..1000000]\n");
        return 2;
    }
    period = us * 1000;
    if (period * count > 120 * NS) {
        fprintf(stderr, "nominal capture duration must not exceed 120 s\n");
        return 2;
    }
    if (uname(&os) != 0 || strcmp(os.sysname, "QNX") != 0
            || !(os.release[0] == '8' && (os.release[1] == '.' || os.release[1] == '\0'))) {
        fprintf(stderr, "requires a running QNX OS 8 target; no data was captured\n");
        return 2;
    }
    if (clock_getres(CLOCK_MONOTONIC, &resolution) != 0) {
        perror("clock_getres");
        return 2;
    }
    if (ClockPeriod(CLOCK_MONOTONIC, NULL, &tick, 0) == -1 || tick.nsec == 0) {
        fprintf(stderr, "could not read QNX monotonic clock tick\n");
        return 2;
    }
    struct sample *rows = calloc((size_t)count, sizeof(*rows));
    if (rows == NULL) {
        perror("calloc");
        return 2;
    }
    int result = 2;
    /* Pre-touch rows before the first sample; output buffered until capture ends. */
    volatile struct sample *warm = rows;
    for (uint64_t i = 0; i < count; ++i) warm[i].release = 0;
    if (now(&release) != 0) {
        perror("clock_gettime");
        goto done;
    }
    release += period;
    volatile uint32_t scratch = 1;
    for (uint64_t i = 0; i < count; ++i, release += period) {
        const struct timespec t = {(time_t)(release / NS), (long)(release % NS)};
        int err;
        do {
            err = clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &t, NULL);
        } while (err == EINTR);
        if (err != 0) {
            fprintf(stderr, "clock_nanosleep: %s\n", strerror(err));
            goto done;
        }
        rows[i].release = release;
        if (now(&rows[i].wake) != 0) {
            perror("clock_gettime wake");
            goto done;
        }
        for (uint64_t j = 0; j < iterations; ++j)
            scratch = scratch * UINT32_C(1664525) + UINT32_C(1013904223);
        if (now(&rows[i].finish) != 0) {
            perror("clock_gettime finish");
            goto done;
        }
    }
    printf("# looplens-v1\n# source=qnx8-probe\n# sysname=%s\n# release=%s\n"
           "# machine=%s\n# clock=CLOCK_MONOTONIC\n# clock_resolution_ns=%" PRIu64
           "\n# qnx_tick_ns=%" PRIu32 "\n# period_ns=%" PRIu64 "\n# samples=%" PRIu64 "\n# work_iterations=%" PRIu64
           "\nseq,release_ns,wake_ns,finish_ns\n",
           os.sysname, os.release, os.machine, to_ns(resolution), (uint32_t)tick.nsec, period, count, iterations);
    for (uint64_t i = 0; i < count; ++i)
        printf("%" PRIu64 ",%" PRIu64 ",%" PRIu64 ",%" PRIu64 "\n",
               i, rows[i].release, rows[i].wake, rows[i].finish);
    if (fflush(stdout) == EOF || ferror(stdout)) {
        fprintf(stderr, "could not write complete capture\n");
        goto done;
    }
    result = 0;
done:
    free(rows);
    return result;
}
