/* Small Linux guest timeout supervisor. The child status never identifies expiry. */
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <getopt.h>
#include <limits.h>
#include <math.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

static int duration(const char *text, double *value)
{
    char *end;
    double scale = 1;
    errno = 0;
    *value = strtod(text, &end);
    if (end == text || errno || !isfinite(*value) || *value < 0)
        return -1;
    if (*end) {
        if (end[1])
            return -1;
        switch (*end) {
        case 's': break;
        case 'm': scale = 60; break;
        case 'h': scale = 3600; break;
        case 'd': scale = 86400; break;
        default: return -1;
        }
    }
    *value *= scale;
    return !isfinite(*value) || *value > INT_MAX ? -1 : 0;
}

static int signal_number(const char *text)
{
    static const struct { const char *name; int number; } names[] = {
        {"HUP", SIGHUP}, {"INT", SIGINT}, {"QUIT", SIGQUIT},
        {"KILL", SIGKILL}, {"TERM", SIGTERM}, {"ALRM", SIGALRM},
        {"USR1", SIGUSR1}, {"USR2", SIGUSR2}, {"PIPE", SIGPIPE},
        {"STOP", SIGSTOP}, {"CONT", SIGCONT},
    };
    char *end;
    long number;
    if (!strncmp(text, "SIG", 3))
        text += 3;
    for (size_t i = 0; i < sizeof(names) / sizeof(names[0]); i++)
        if (!strcmp(text, names[i].name))
            return names[i].number;
    errno = 0;
    number = strtol(text, &end, 10);
    return !errno && end != text && !*end && number > 0 && number < NSIG
        ? (int)number : -1;
}

static double monotonic(void)
{
    struct timespec now;
    if (clock_gettime(CLOCK_MONOTONIC, &now)) {
        perror("timeout: clock_gettime");
        exit(125);
    }
    return now.tv_sec + now.tv_nsec / 1e9;
}

static void send_signal(pid_t child, int foreground, int number)
{
    kill(foreground ? child : -child, number);
    /* A stopped command must be allowed to act on a pending termination. */
    if (number != SIGKILL && number != SIGSTOP)
        kill(foreground ? child : -child, SIGCONT);
}

static int reap_descendants(void)
{
    const long supervisor = (long)getpid();
    for (;;) {
        pid_t waited = waitpid(-1, NULL, WNOHANG);
        if (waited > 0 || (waited < 0 && errno == EINTR))
            continue;
        if (waited < 0)
            return errno == ECHILD ? 0 : -1;
        /* Nested supervisors may have made new process groups. Kill adopted
         * children too, repeating as their descendants are reparented to us. */
        DIR *processes = opendir("/proc");
        if (!processes)
            return -1;
        struct dirent *entry;
        int error = 0;
        for (;;) {
            errno = 0;
            entry = readdir(processes);
            if (!entry) {
                error = errno;
                break;
            }
            char *end;
            long pid = strtol(entry->d_name, &end, 10);
            if (end == entry->d_name || *end || pid <= 0 || pid > INT_MAX)
                continue;
            char path[80], line[256];
            snprintf(path, sizeof(path), "/proc/%ld/status", pid);
            FILE *status = fopen(path, "r");
            if (!status) {
                if (errno == ENOENT || errno == ESRCH)
                    continue;
                error = errno;
                break;
            }
            while (fgets(line, sizeof(line), status)) {
                long parent;
                if (sscanf(line, "PPid: %ld", &parent) == 1) {
                    if (parent == supervisor)
                        kill((pid_t)pid, SIGKILL);
                    break;
                }
            }
            if (ferror(status))
                error = errno ? errno : EIO;
            fclose(status);
            if (error)
                break;
        }
        closedir(processes);
        if (error) {
            errno = error;
            return -1;
        }
        while (waitpid(-1, NULL, 0) < 0 && errno == EINTR)
            ;
    }
}

int main(int argc, char **argv)
{
    static const struct option options[] = {
        {"foreground", no_argument, NULL, 'f'},
        {"signal", required_argument, NULL, 's'},
        {"kill-after", required_argument, NULL, 'k'},
        {NULL, 0, NULL, 0},
    };
    int foreground = 0, termination = SIGTERM, option, status = 0;
    int expired = 0, failed = 0;
    double seconds, grace = 0, deadline, kill_deadline = 0;
    sigset_t blocked, original;
    pid_t child;

    while ((option = getopt_long(argc, argv, "+s:k:", options, NULL)) != -1) {
        switch (option) {
        case 'f': foreground = 1; break;
        case 's':
            termination = signal_number(optarg);
            if (termination < 0)
                goto invalid;
            break;
        case 'k':
            if (duration(optarg, &grace))
                goto invalid;
            break;
        default: goto invalid;
        }
    }
    if (optind + 1 >= argc || duration(argv[optind++], &seconds))
        goto invalid;

    sigemptyset(&blocked);
    sigaddset(&blocked, SIGCHLD);
    sigaddset(&blocked, SIGTERM);
    sigaddset(&blocked, SIGINT);
    sigaddset(&blocked, SIGHUP);
    sigaddset(&blocked, SIGQUIT);
    if (sigprocmask(SIG_BLOCK, &blocked, &original)) {
        perror("timeout: sigprocmask");
        return 125;
    }
    /* Adopt and reap group descendants after stopping the command. */
    if (!foreground && prctl(PR_SET_CHILD_SUBREAPER, 1)) {
        perror("timeout: subreaper");
        return 125;
    }
    deadline = seconds ? monotonic() + seconds : 0;
    child = fork();
    if (child < 0) {
        perror("timeout: fork");
        return 125;
    }
    if (!child) {
        if (!foreground && setpgid(0, 0))
            _exit(125);
        if (sigprocmask(SIG_SETMASK, &original, NULL))
            _exit(125);
        execvp(argv[optind], argv + optind);
        int error = errno;
        perror("timeout: exec");
        _exit(error == ENOENT ? 127 : 126);
    }
    if (!foreground && setpgid(child, child) && errno != EACCES && errno != ESRCH) {
        perror("timeout: setpgid");
        kill(child, SIGKILL);
        failed = 1;
    }

    for (;;) {
        pid_t waited = waitpid(child, &status, WNOHANG);
        if (waited == child)
            break;
        if (waited < 0) {
            if (errno == EINTR)
                continue;
            failed = 1;
            break;
        }
        double now = monotonic();
        if (deadline && now >= deadline) {
            expired = 1;
            deadline = 0;
            send_signal(child, foreground, termination);
            if (grace && !kill_deadline)
                kill_deadline = now + grace;
        }
        if (kill_deadline && now >= kill_deadline) {
            send_signal(child, foreground, SIGKILL);
            kill_deadline = 0;
        }
        double next = deadline;
        if (kill_deadline && (!next || kill_deadline < next))
            next = kill_deadline;
        struct timespec delay, *delay_ptr = NULL;
        if (next) {
            double remaining = next - now;
            if (remaining < 0)
                remaining = 0;
            delay.tv_sec = (time_t)remaining;
            delay.tv_nsec = (long)((remaining - delay.tv_sec) * 1e9);
            delay_ptr = &delay;
        }
        int received = sigtimedwait(&blocked, NULL, delay_ptr);
        if (received > 0 && received != SIGCHLD) {
            send_signal(child, foreground, received);
            if (grace && !kill_deadline)
                kill_deadline = monotonic() + grace;
        } else if (received < 0 && errno != EAGAIN && errno != EINTR) {
            perror("timeout: sigtimedwait");
            send_signal(child, foreground, SIGKILL);
            failed = 1;
        }
    }
    if (!foreground) {
        send_signal(child, 0, SIGKILL);
        if (reap_descendants()) {
            perror("timeout: reap descendants");
            failed = 1;
        }
    }
    if (failed)
        return 125;
    if (expired && WIFSIGNALED(status) && WTERMSIG(status) == SIGKILL)
        return 128 + SIGKILL;
    if (expired)
        return 124;
    return WIFEXITED(status) ? WEXITSTATUS(status) : 128 + WTERMSIG(status);

invalid:
    fprintf(stderr, "usage: timeout [--foreground] [-s SIGNAL] [-k DURATION] DURATION COMMAND [ARG...]\n");
    return 125;
}
