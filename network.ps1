param([switch]$Undo)
$ErrorActionPreference = 'Stop'
$nic = Get-NetAdapter -Name Ethernet
if ($nic.InterfaceDescription -ne 'Realtek USB FE Family Controller') { throw 'Check the dedicated phone adapter first.' }
$ip = '192.168.247.1'
$rules = 'Deskline dedicated phone'
if ($Undo) {
    Get-NetFirewallRule -Group $rules -ErrorAction SilentlyContinue | Remove-NetFirewallRule
    if (Get-NetIPAddress -InterfaceIndex $nic.ifIndex -IPAddress $ip -ErrorAction SilentlyContinue) {
        Remove-NetIPAddress -InterfaceIndex $nic.ifIndex -IPAddress $ip -Confirm:$false
        Set-NetIPInterface -InterfaceIndex $nic.ifIndex -AddressFamily IPv4 -Dhcp Enabled
    }
    exit
}
if (!(Get-NetIPAddress -InterfaceIndex $nic.ifIndex -IPAddress $ip -ErrorAction SilentlyContinue)) {
    if ((Get-NetIPInterface -InterfaceIndex $nic.ifIndex -AddressFamily IPv4).Dhcp -ne 'Enabled') { throw 'Adapter already has manual settings' }
    if (Get-NetRoute -DestinationPrefix 192.168.247.0/24 -ErrorAction SilentlyContinue) { throw 'Subnet in use' }
    New-NetIPAddress -InterfaceIndex $nic.ifIndex -IPAddress $ip -PrefixLength 24
}
Get-NetFirewallRule -Group $rules -ErrorAction SilentlyContinue | Remove-NetFirewallRule
$common = @{Group=$rules; InterfaceAlias=$nic.Name; Direction='Inbound'; Action='Allow'; Profile='Any'}
New-NetFirewallRule @common -DisplayName 'Deskline DHCP' -Protocol UDP -LocalPort 67 -RemotePort 68
New-NetFirewallRule @common -DisplayName 'Deskline calls' -Protocol UDP -LocalPort 5060,18000 -RemoteAddress 192.168.247.2
New-NetFirewallRule @common -DisplayName 'Deskline setup' -Protocol TCP -LocalPort 8088 -RemoteAddress 192.168.247.2
