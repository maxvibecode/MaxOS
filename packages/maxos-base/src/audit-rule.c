/* SPDX-License-Identifier: GPL-3.0-or-later
 *
 * The journal keeps the kernel's security messages, for example when AppArmor stops a
 * program. For that it switches the kernel's auditing on, and then the kernel also follows
 * every system call of every program, although no rule asks for one: each call takes a
 * fifth longer. This adds the rule Fedora uses for the same reason ("-a task,never"):
 * don't follow programs. All security messages still arrive. Numbers: docs/TUNING.md
 */
#include <errno.h>
#include <linux/audit.h>
#include <linux/netlink.h>
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <unistd.h>

int main(void)
{
	struct {
		struct nlmsghdr head;
		struct audit_rule_data rule;
	} ask = {
		.head = { .nlmsg_len = sizeof(ask), .nlmsg_type = AUDIT_ADD_RULE, .nlmsg_flags = NLM_F_REQUEST | NLM_F_ACK, .nlmsg_seq = 1 },
		.rule = { .flags = AUDIT_FILTER_TASK, .action = AUDIT_NEVER },
	};
	struct {
		struct nlmsghdr head;
		struct nlmsgerr error;
		char rest[1024];
	} answer;
	struct sockaddr_nl kernel = { .nl_family = AF_NETLINK };
	int link = socket(AF_NETLINK, SOCK_RAW | SOCK_CLOEXEC, NETLINK_AUDIT);

	memset(ask.rule.mask, 0xff, sizeof(ask.rule.mask));
	if (link < 0 || sendto(link, &ask, sizeof(ask), 0, (struct sockaddr *)&kernel, sizeof(kernel)) < 0
			|| recv(link, &answer, sizeof(answer), 0) < (ssize_t)sizeof(answer.head) + (ssize_t)sizeof(int)) {
		perror("audit-rule");
		return 1;
	}
	close(link);
	if (answer.head.nlmsg_type == NLMSG_ERROR && answer.error.error && answer.error.error != -EEXIST) {
		fprintf(stderr, "audit-rule: %s\n", strerror(-answer.error.error));
		return 1;
	}
	return 0;
}
