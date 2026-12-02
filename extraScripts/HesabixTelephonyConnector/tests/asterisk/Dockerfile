FROM ubuntu:24.04
ENV DEBIAN_FRONTEND=noninteractive PYTHONUNBUFFERED=1
RUN printf '#!/bin/sh\nexit 101\n' >/usr/sbin/policy-rc.d \
 && chmod 755 /usr/sbin/policy-rc.d \
 && apt-get update \
 && apt-get install -y --no-install-recommends asterisk asterisk-modules python3 ca-certificates \
 && rm -rf /var/lib/apt/lists/* \
 && test -f /usr/lib/asterisk/modules/app_audiosocket.so \
 && test -f /usr/lib/asterisk/modules/res_audiosocket.so
COPY app /arc/app
COPY dialplan/hesabix-softphone-relay.conf.sample /arc/relay.conf
COPY tests/asterisk /arc/rehearsal
RUN chown -R asterisk:asterisk /var/run/asterisk /var/log/asterisk /var/lib/asterisk /var/spool/asterisk \
 && chmod 755 /arc/rehearsal/run.sh
USER asterisk
WORKDIR /arc
ENTRYPOINT ["/arc/rehearsal/run.sh"]
