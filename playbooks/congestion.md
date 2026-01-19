# Congestion Troubleshooting Playbook

## Overview
This playbook covers troubleshooting steps for network congestion events where traffic demand exceeds link capacity.

## Symptoms
- High interface utilization (>90%)
- Increased latency
- Packet drops/loss
- Queue overflow alarms

## Initial Assessment

### 1. Verify Congestion
```
show interface <if> | include utilization
show interface <if> counters | include drops
show qos statistics <if>
```

### 2. Identify Traffic Pattern
```
show flow top-n 10 interface <if>
show traffic history <if> last 1h
```

### 3. Check for Misconfiguration
```
show qos policy interface <if>
show interface <if> rate-limit
```

## Common Causes

1. **Traffic Spike**: Sudden increase in legitimate traffic
   - Check for batch jobs, backups, or scheduled transfers
   - Review traffic patterns vs baseline

2. **DDoS/Attack**: Malicious traffic flood
   - Check for unusual source patterns
   - Enable traffic scrubbing if available

3. **Routing Change**: Traffic shifted to this link
   - Review BGP/IGP route changes
   - Check if alternate paths available

4. **Hardware Degradation**: Link not performing at rated speed
   - Check for CRC errors, interface errors
   - Verify optic levels

## Mitigation Steps

### Short-term
- Enable traffic policing/shaping
- Activate QoS priority for critical traffic
- Redirect non-critical traffic if alternate path exists

### Long-term
- Capacity upgrade
- Traffic engineering improvements
- Review network design

## Escalation
If congestion persists after mitigation:
1. Notify capacity planning team
2. Open ticket with vendor if hardware issue
3. Engage network architecture for design review
