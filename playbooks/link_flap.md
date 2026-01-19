# Link Flap Troubleshooting Playbook

## Overview
Link flapping occurs when a network interface repeatedly transitions between up and down states, causing routing instability and service disruption.

## Symptoms
- Frequent link up/down alarms
- Interface error counters incrementing
- BGP/OSPF route flapping
- Intermittent connectivity

## Initial Assessment

### 1. Check Link Status and History
```
show interface <if> status
show logging | include <if>
show interface <if> counters errors
```

### 2. Check Physical Layer
```
show interface <if> transceiver
show environment
```

### 3. Review Recent Changes
```
show configuration history last 24h
show interface <if> configuration
```

## Common Causes

1. **Physical Layer Issues**
   - Faulty cable or fiber
   - Dirty or damaged optics
   - Loose connections

2. **Hardware Failure**
   - Failing line card
   - Bad port
   - Transceiver malfunction

3. **Remote End Problem**
   - Issue on peer device
   - Speed/duplex mismatch
   - Auto-negotiation issues

4. **Environmental**
   - Temperature extremes
   - Power fluctuations
   - EMI interference

## Mitigation Steps

### Immediate
- Enable interface dampening to prevent routing churn
- Move traffic to alternate path if available

### Diagnostic
1. Check both ends of the link
2. Clean optic connections
3. Try spare optics/cable
4. Check for EMI sources

### Resolution
- Replace faulty hardware
- Fix configuration mismatch
- Address environmental issue

## Escalation
- Hardware replacement requires on-site dispatch
- If remote end, coordinate with peer NOC
- Chronic issues may need vendor RMA
