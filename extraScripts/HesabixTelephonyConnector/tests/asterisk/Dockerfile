FROM ubuntu:24.04
ENV DEBIAN_FRONTEND=noninteractive PYTHONUNBUFFERED=1
COPY tests/asterisk/install.sh /tmp/arc-install.sh
RUN /bin/bash -n /tmp/arc-install.sh && /bin/bash /tmp/arc-install.sh && rm /tmp/arc-install.sh
COPY app /arc/app
COPY dialplan/hesabix-softphone-relay.conf.sample /arc/relay.conf
COPY tests/asterisk /arc/rehearsal
RUN /bin/bash -n /arc/rehearsal/run.sh && python3 -m compileall -q /arc/app /arc/rehearsal && chmod 755 /arc/rehearsal/run.sh
USER asterisk
WORKDIR /arc
ENTRYPOINT ["/arc/rehearsal/run.sh"]
