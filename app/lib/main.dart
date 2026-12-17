import 'dart:async';
import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;
import 'package:shared_preferences/shared_preferences.dart';

void main() => runApp(const NovaAgentApp());

class NovaAgentApp extends StatelessWidget {
  const NovaAgentApp({super.key});
  @override
  Widget build(BuildContext context) => MaterialApp(
    title: 'Nova Agent', debugShowCheckedModeBanner: false,
    theme: ThemeData(useMaterial3: true, brightness: Brightness.dark,
      scaffoldBackgroundColor: const Color(0xFF080D18),
      colorScheme: ColorScheme.fromSeed(seedColor: const Color(0xFF35B9FF), brightness: Brightness.dark)),
    home: const AgentHome(),
  );
}

class AgentHome extends StatefulWidget {
  const AgentHome({super.key});
  @override
  State<AgentHome> createState() => _AgentHomeState();
}

class _AgentHomeState extends State<AgentHome> {
  String agent = 'NOVA', baseUrl = '', token = '';
  final input = TextEditingController();
  List messages = [], tasks = [], agents = [];
  bool busy = false, sending = false, connected = false;
  String? error;
  Timer? timer;
  Color get accent => agent == 'NOVA' ? const Color(0xFF35B9FF) : const Color(0xFFAA83FF);
  String get url => baseUrl.trim().replaceFirst(RegExp(r'/+

  @override
  void initState() { super.initState(); load(); }

  Future<void> load() async {
    final p = await SharedPreferences.getInstance();
    baseUrl = p.getString('serverUrl') ?? '';
    token = p.getString('token') ?? '';
    if (mounted) setState(() {});
    await refresh();
    timer = Timer.periodic(const Duration(seconds: 6), (_) => refresh(silent: true));
  }

  @override
  void dispose() { timer?.cancel(); input.dispose(); super.dispose(); }

  Future<dynamic> api(String method, String path, {Object? body}) async {
    final validation = validateServerUrl(url);
    if (validation != null) throw FormatException(validation);
    final req = http.Request(method, Uri.parse('$url$path'))..headers.addAll(headers);
    if (body != null) req.body = jsonEncode(body);
    final res = await http.Response.fromStream(await req.send().timeout(const Duration(seconds: 15)));
    if (res.statusCode < 200 || res.statusCode >= 300) throw Exception('HTTP ${res.statusCode}: ${res.body}');
    return res.body.isEmpty ? null : jsonDecode(res.body);
  }

  Future<void> refresh({bool silent = false}) async {
    if (busy || url.isEmpty || token.isEmpty) { if (!silent && mounted) setState(() { connected = false; }); return; }
    busy = true;
    try {
      final r = await Future.wait([api('GET','/agents'), api('GET','/messages/$agent'), api('GET','/tasks?agent=$agent')]);
      if (!mounted) return;
      setState(() { agents = r[0] as List; messages = r[1] as List; tasks = r[2] as List; connected = true; error = null; });
    } catch (e) {
      if (mounted) setState(() { connected = false; error = e.toString().replaceFirst('Exception: ',''); });
    } finally { busy = false; }
  }

  Future<void> send() async {
    final text = input.text.trim();
    if (text.isEmpty || sending) return;
    if (url.isEmpty || token.isEmpty) { await settings(); return; }
    setState(() => sending = true); input.clear();
    try { await api('POST','/tasks',body:{'agent':agent,'prompt':text}); await refresh(); }
    catch(e) { input.text = text; snack(e.toString()); }
    finally { if(mounted) setState(() => sending = false); }
  }

  Future<void> control(String status) async {
    try { await api('POST','/agents/$agent/control',body:{'status':status}); await refresh(); snack('Commande envoyée.'); }
    catch(e) { snack(e.toString()); }
  }

  Future<void> decide(int id, String decision) async {
    try { await api('POST','/tasks/$id/decision',body:{'decision':decision}); await refresh(); snack('Décision envoyée.'); }
    catch(e) { snack(e.toString()); }
  }

  Future<void> settings() async {
    final u = TextEditingController(text: baseUrl), t = TextEditingController(text: token);
    final ok = await showModalBottomSheet<bool>(context:context, isScrollControlled:true,
      builder:(ctx)=>Padding(padding:EdgeInsets.fromLTRB(20,20,20,MediaQuery.of(ctx).viewInsets.bottom+24),
        child:Column(mainAxisSize:MainAxisSize.min,crossAxisAlignment:CrossAxisAlignment.start,children:[
          const Text('Connexion au serveur',style:TextStyle(fontSize:20,fontWeight:FontWeight.bold)),
          const SizedBox(height:12), TextField(controller:u,decoration:const InputDecoration(labelText:'URL du serveur',hintText:'http://192.168.1.20:8787')),
          const SizedBox(height:10), TextField(controller:t,obscureText:true,decoration:const InputDecoration(labelText:'Jeton d’accès')),
          const SizedBox(height:16), SizedBox(width:double.infinity,child:FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Enregistrer'))),
        ])));
    if(ok==true) {
      final validation = validateServerUrl(u.text);
      if (validation != null) {
        u.dispose(); t.dispose();
        snack(validation);
        return;
      }
      baseUrl=u.text.trim().replaceFirst(RegExp(r'/+
  }

  void snack(String s) { if(mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content:Text(s),behavior:SnackBarBehavior.floating)); }

  Map? get activeAgent { for(final a in agents) { if(a is Map && a['id']==agent) return a; } return null; }
  String get status => (activeAgent?['status'] ?? (connected?'idle':'hors ligne')).toString();
  String get controlStatus => (activeAgent?['control'] ?? 'run').toString();

  @override
  Widget build(BuildContext context) {
    final pending=tasks.where((t)=>t is Map && t['status']=='needs_review').toList();
    return Scaffold(
      appBar:AppBar(title:const Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
        Text('NOVA AGENT',style:TextStyle(fontWeight:FontWeight.w900,letterSpacing:1.2)),
        Text('CENTRE DE CONTRÔLE',style:TextStyle(fontSize:10,color:Colors.white54,letterSpacing:1.4))]),
        actions:[IconButton(onPressed:()=>refresh(),icon:const Icon(Icons.refresh)),IconButton(onPressed:settings,icon:const Icon(Icons.settings))]),
      body:Column(children:[
        Padding(padding:const EdgeInsets.fromLTRB(14,8,14,12),child:Row(children:[
          Expanded(child:agentTab('NOVA','Langage & compilateur',Colors.lightBlue,Icons.code)),
          const SizedBox(width:10),Expanded(child:agentTab('NOVAOS','Système',const Color(0xFFAA83FF),Icons.desktop_windows)),
        ])),
        Container(margin:const EdgeInsets.symmetric(horizontal:14),padding:const EdgeInsets.all(12),
          decoration:BoxDecoration(color:const Color(0xFF111A2B),borderRadius:BorderRadius.circular(16),border:Border.all(color:const Color(0xFF243149))),
          child:Column(children:[
            Row(children:[Icon(Icons.circle,size:9,color:connected?Colors.greenAccent:Colors.orange),const SizedBox(width:8),
              Expanded(child:Text(connected?'État : $status':'Serveur non connecté',style:const TextStyle(fontWeight:FontWeight.w600))),
              Text('${tasks.length} tâche(s)',style:const TextStyle(color:Colors.white54,fontSize:12))]),
            const SizedBox(height:10),Row(children:[
              Expanded(child:controlButton('Reprendre','run',Icons.play_arrow)),
              const SizedBox(width:6),Expanded(child:controlButton('Pause','pause',Icons.pause)),
              const SizedBox(width:6),Expanded(child:controlButton('Stop','stop',Icons.stop)),
            ])
          ])),
        if(error!=null) Padding(padding:const EdgeInsets.all(10),child:Text(error!,maxLines:2,overflow:TextOverflow.ellipsis,style:const TextStyle(color:Colors.orangeAccent,fontSize:11))),
        Expanded(child:RefreshIndicator(onRefresh:refresh,child:ListView(padding:const EdgeInsets.all(14),children:[
          if(messages.isEmpty) Padding(padding:const EdgeInsets.symmetric(vertical:48),child:Column(children:[
            Icon(agent=='NOVA'?Icons.code:Icons.desktop_windows,size:48,color:accent),
            const SizedBox(height:12),Text('Discussion $agent',style:const TextStyle(fontSize:19,fontWeight:FontWeight.bold)),
            const SizedBox(height:6),const Text('Décris une mission à confier à cet agent.',textAlign:TextAlign.center,style:TextStyle(color:Colors.white54))
          ])),
          ...messages.map((m)=>messageBubble(m)),
          if(pending.isNotEmpty) const Padding(padding:EdgeInsets.symmetric(vertical:10),child:Text('VALIDATIONS EN ATTENTE',style:TextStyle(color:Colors.amber,fontWeight:FontWeight.bold))),
          ...pending.map((t)=>reviewCard(t)),
          if(tasks.isNotEmpty) const Padding(padding:EdgeInsets.only(top:12,bottom:6),child:Text('ACTIVITÉ RÉCENTE',style:TextStyle(color:Colors.white54,fontWeight:FontWeight.bold,fontSize:11))),
          ...tasks.take(10).map((t)=>taskActivityCard(t))
        ]))),
        SafeArea(top:false,child:Padding(padding:const EdgeInsets.fromLTRB(12,8,12,10),child:Row(children:[
          Expanded(child:TextField(controller:input,minLines:1,maxLines:4,onSubmitted:(_)=>send(),decoration:InputDecoration(hintText:'Écrire à $agent...',filled:true,fillColor:const Color(0xFF111A2B),border:OutlineInputBorder(borderRadius:BorderRadius.circular(18))))),
          const SizedBox(width:8),SizedBox(height:48,width:48,child:FilledButton(onPressed:sending?null:send,style:FilledButton.styleFrom(backgroundColor:accent,padding:EdgeInsets.zero),child:sending?const SizedBox(width:18,height:18,child:CircularProgressIndicator(strokeWidth:2)):const Icon(Icons.send,color:Colors.black)))
        ])))
      ]));
  }

  Widget agentTab(String name,String subtitle,Color color,IconData icon) {
    final selected=agent==name;
    return InkWell(borderRadius:BorderRadius.circular(15),onTap:(){setState(()=>agent=name);refresh();},
      child:Container(padding:const EdgeInsets.all(12),decoration:BoxDecoration(color:selected?color.withOpacity(.14):const Color(0xFF111A2B),borderRadius:BorderRadius.circular(15),border:Border.all(color:selected?color:const Color(0xFF26334A))),
        child:Row(children:[Icon(icon,color:color),const SizedBox(width:8),Expanded(child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
          Text(name,style:TextStyle(fontWeight:FontWeight.bold,color:selected?color:Colors.white)),Text(subtitle,style:const TextStyle(fontSize:9,color:Colors.white54),maxLines:1,overflow:TextOverflow.ellipsis)
        ]))])));
  }

  Widget controlButton(String label,String command,IconData icon)=>OutlinedButton.icon(
    onPressed:connected?()=>control(command):null,icon:Icon(icon,size:15),label:Text(label,style:const TextStyle(fontSize:10)),
    style:OutlinedButton.styleFrom(padding:const EdgeInsets.symmetric(horizontal:3,vertical:8),foregroundColor:controlStatus==command?accent:Colors.white70));

  Widget messageBubble(dynamic m) {
    final role=(m['role']??'assistant').toString(), mine=role=='user', system=role=='system';
    return Align(alignment:system?Alignment.center:mine?Alignment.centerRight:Alignment.centerLeft,
      child:Container(constraints:const BoxConstraints(maxWidth:620),margin:const EdgeInsets.symmetric(vertical:5),padding:const EdgeInsets.all(12),
        decoration:BoxDecoration(color:system?const Color(0xFF332B1B):mine?accent.withOpacity(.17):const Color(0xFF151F31),borderRadius:BorderRadius.circular(15)),
        child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
          Text(system?'SYSTÈME':mine?'TOI':agent,style:TextStyle(fontSize:9,fontWeight:FontWeight.bold,color:system?Colors.amber:mine?accent:Colors.white54)),
          const SizedBox(height:5),SelectableText((m['content']??'').toString(),style:const TextStyle(fontSize:13,height:1.35))
        ])));
  }


  Widget taskActivityCard(dynamic t) {
    final status = (t['status'] ?? 'inconnu').toString();
    final result = (t['result'] ?? '').toString();
    final applied = status == 'applied_local' || status == 'apply_failed';
    final color = status == 'applied_local' ? Colors.greenAccent
        : status == 'apply_failed' ? Colors.redAccent
        : status == 'applying' ? Colors.amber : Colors.white54;
    return Card(
      color: const Color(0xFF111A2B),
      child: ExpansionTile(
        tilePadding: const EdgeInsets.symmetric(horizontal: 12),
        childrenPadding: const EdgeInsets.fromLTRB(12, 0, 12, 12),
        title: Text('Tâche #${t['id']}',
            style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 13)),
        subtitle: Text((t['prompt'] ?? '').toString(),
            maxLines: 2, overflow: TextOverflow.ellipsis,
            style: const TextStyle(fontSize: 11, color: Colors.white60)),
        trailing: Text(status, style: TextStyle(fontSize: 10, color: color)),
        children: [
          if (applied) ...[
            Row(children: [
              Icon(status == 'applied_local' ? Icons.check_circle : Icons.error,
                  size: 16, color: color),
              const SizedBox(width: 6),
              Expanded(child: Text(status == 'applied_local'
                  ? 'Patch appliqué dans une branche locale isolée.'
                  : 'Application impossible : consulte le détail ci-dessous.',
                  style: TextStyle(fontSize: 11, color: color))),
            ]),
            const SizedBox(height: 8),
          ],
          if (result.isNotEmpty)
            Container(
              width: double.infinity,
              padding: const EdgeInsets.all(9),
              decoration: BoxDecoration(
                color: const Color(0xFF080D18),
                borderRadius: BorderRadius.circular(8),
              ),
              child: SelectableText(result,
                  style: const TextStyle(fontSize: 11, height: 1.4)),
            )
          else
            const Text('Aucun résultat détaillé pour le moment.',
                style: TextStyle(fontSize: 11, color: Colors.white54)),
        ],
      ),
    );
  }

  Widget reviewCard(dynamic t) {
    final id = t['id'] as int;
    final raw = (t['result'] ?? '').toString();
    Map<String, dynamic>? proposal;
    try {
      final decoded = jsonDecode(raw);
      if (decoded is Map && decoded['status'] == 'needs_human_review' && decoded['files'] is List) {
        proposal = Map<String, dynamic>.from(decoded);
      }
    } catch (_) {}

    final files = (proposal?['files'] as List?) ?? const [];
    final risks = (proposal?['risks'] as List?) ?? const [];
    final canApprove = proposal != null && files.isNotEmpty;
    return Card(
      color: const Color(0xFF201D19),
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text('Tâche #$id', style: const TextStyle(color: Colors.amber, fontWeight: FontWeight.bold)),
          const SizedBox(height: 6),
          if (proposal == null)
            SelectableText(raw.isEmpty ? 'Proposition à examiner' : raw)
          else if (files.isEmpty)
            const Text(
              'Aucun patch exploitable à approuver. Consulte les risques ou relance la tâche.',
              style: TextStyle(color: Colors.amber, fontSize: 12),
            )
          else ...[
            Text((proposal['summary'] ?? 'Proposition sans résumé').toString(),
                style: const TextStyle(fontWeight: FontWeight.w600)),
            const SizedBox(height: 8),
            Text('${files.length} fichier(s) proposé(s)',
                style: const TextStyle(color: Colors.white70, fontSize: 12)),
            ...files.map((entry) {
              final file = entry is Map ? entry : const {};
              return ExpansionTile(
                tilePadding: EdgeInsets.zero,
                title: Text((file['path'] ?? 'Fichier inconnu').toString(),
                    style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600)),
                subtitle: Text((file['reason'] ?? '').toString(),
                    style: const TextStyle(fontSize: 11)),
                children: [
                  Container(
                    width: double.infinity,
                    padding: const EdgeInsets.all(8),
                    decoration: BoxDecoration(
                      color: const Color(0xFF0A101B),
                      borderRadius: BorderRadius.circular(8),
                    ),
                    child: SelectableText((file['diff'] ?? '').toString(),
                        style: const TextStyle(fontFamily: 'monospace', fontSize: 10)),
                  ),
                ],
              );
            }),
            if (risks.isNotEmpty) ...[
              const SizedBox(height: 6),
              const Text('Risques à vérifier', style: TextStyle(color: Colors.amber, fontWeight: FontWeight.w600)),
              ...risks.map((risk) => Text('• $risk', style: const TextStyle(fontSize: 11))),
            ],
          ],
          const SizedBox(height: 6),
          const Text('Après approbation, le worker applique le patch dans une branche locale isolée. Aucun push GitHub n’est effectué.',
              style: TextStyle(color: Colors.white54, fontSize: 10)),
          const SizedBox(height: 8),
          Wrap(spacing: 6, children: [
            FilledButton(
              onPressed: canApprove ? () => decide(id, 'approve') : null,
              child: const Text('Approuver'),
            ),
            OutlinedButton(onPressed: () => decide(id, 'reject'), child: const Text('Refuser')),
            TextButton(onPressed: () => decide(id, 'retry'), child: const Text('Réessayer')),
          ]),
        ]),
      ),
    );
  }
}

), '');
  String? validateServerUrl(String value) {
    final parsed = Uri.tryParse(value.trim());
    if (parsed == null || !parsed.hasScheme ||
        !['http', 'https'].contains(parsed.scheme.toLowerCase()) ||
        parsed.host.isEmpty || parsed.userInfo.isNotEmpty ||
        parsed.hasQuery || parsed.hasFragment) {
      return 'Adresse invalide. Exemple : http://192.168.1.20:8787';
    }
    return null;
  }
  Map<String,String> get headers => {'X-Agent-Token': token, 'Content-Type': 'application/json'};

  @override
  void initState() { super.initState(); load(); }

  Future<void> load() async {
    final p = await SharedPreferences.getInstance();
    baseUrl = p.getString('serverUrl') ?? '';
    token = p.getString('token') ?? '';
    if (mounted) setState(() {});
    await refresh();
    timer = Timer.periodic(const Duration(seconds: 6), (_) => refresh(silent: true));
  }

  @override
  void dispose() { timer?.cancel(); input.dispose(); super.dispose(); }

  Future<dynamic> api(String method, String path, {Object? body}) async {
    final req = http.Request(method, Uri.parse('$url$path'))..headers.addAll(headers);
    if (body != null) req.body = jsonEncode(body);
    final res = await http.Response.fromStream(await req.send().timeout(const Duration(seconds: 15)));
    if (res.statusCode < 200 || res.statusCode >= 300) throw Exception('HTTP ${res.statusCode}: ${res.body}');
    return res.body.isEmpty ? null : jsonDecode(res.body);
  }

  Future<void> refresh({bool silent = false}) async {
    if (busy || url.isEmpty || token.isEmpty) { if (!silent && mounted) setState(() { connected = false; }); return; }
    busy = true;
    try {
      final r = await Future.wait([api('GET','/agents'), api('GET','/messages/$agent'), api('GET','/tasks?agent=$agent')]);
      if (!mounted) return;
      setState(() { agents = r[0] as List; messages = r[1] as List; tasks = r[2] as List; connected = true; error = null; });
    } catch (e) {
      if (mounted) setState(() { connected = false; error = e.toString().replaceFirst('Exception: ',''); });
    } finally { busy = false; }
  }

  Future<void> send() async {
    final text = input.text.trim();
    if (text.isEmpty || sending) return;
    if (url.isEmpty || token.isEmpty) { await settings(); return; }
    setState(() => sending = true); input.clear();
    try { await api('POST','/tasks',body:{'agent':agent,'prompt':text}); await refresh(); }
    catch(e) { input.text = text; snack(e.toString()); }
    finally { if(mounted) setState(() => sending = false); }
  }

  Future<void> control(String status) async {
    try { await api('POST','/agents/$agent/control',body:{'status':status}); await refresh(); snack('Commande envoyée.'); }
    catch(e) { snack(e.toString()); }
  }

  Future<void> decide(int id, String decision) async {
    try { await api('POST','/tasks/$id/decision',body:{'decision':decision}); await refresh(); snack('Décision envoyée.'); }
    catch(e) { snack(e.toString()); }
  }

  Future<void> settings() async {
    final u = TextEditingController(text: baseUrl), t = TextEditingController(text: token);
    final ok = await showModalBottomSheet<bool>(context:context, isScrollControlled:true,
      builder:(ctx)=>Padding(padding:EdgeInsets.fromLTRB(20,20,20,MediaQuery.of(ctx).viewInsets.bottom+24),
        child:Column(mainAxisSize:MainAxisSize.min,crossAxisAlignment:CrossAxisAlignment.start,children:[
          const Text('Connexion au serveur',style:TextStyle(fontSize:20,fontWeight:FontWeight.bold)),
          const SizedBox(height:12), TextField(controller:u,decoration:const InputDecoration(labelText:'URL du serveur',hintText:'http://192.168.1.20:8787')),
          const SizedBox(height:10), TextField(controller:t,obscureText:true,decoration:const InputDecoration(labelText:'Jeton d’accès')),
          const SizedBox(height:16), SizedBox(width:double.infinity,child:FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Enregistrer'))),
        ])));
    if(ok==true) {
      baseUrl=u.text.trim(); token=t.text.trim();
      final p=await SharedPreferences.getInstance(); await p.setString('serverUrl',baseUrl); await p.setString('token',token);
      if(mounted) setState((){}); await refresh();
    }
    u.dispose(); t.dispose();
  }

  void snack(String s) { if(mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content:Text(s),behavior:SnackBarBehavior.floating)); }

  Map? get activeAgent { for(final a in agents) { if(a is Map && a['id']==agent) return a; } return null; }
  String get status => (activeAgent?['status'] ?? (connected?'idle':'hors ligne')).toString();
  String get controlStatus => (activeAgent?['control'] ?? 'run').toString();

  @override
  Widget build(BuildContext context) {
    final pending=tasks.where((t)=>t is Map && t['status']=='needs_review').toList();
    return Scaffold(
      appBar:AppBar(title:const Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
        Text('NOVA AGENT',style:TextStyle(fontWeight:FontWeight.w900,letterSpacing:1.2)),
        Text('CENTRE DE CONTRÔLE',style:TextStyle(fontSize:10,color:Colors.white54,letterSpacing:1.4))]),
        actions:[IconButton(onPressed:()=>refresh(),icon:const Icon(Icons.refresh)),IconButton(onPressed:settings,icon:const Icon(Icons.settings))]),
      body:Column(children:[
        Padding(padding:const EdgeInsets.fromLTRB(14,8,14,12),child:Row(children:[
          Expanded(child:agentTab('NOVA','Langage & compilateur',Colors.lightBlue,Icons.code)),
          const SizedBox(width:10),Expanded(child:agentTab('NOVAOS','Système',const Color(0xFFAA83FF),Icons.desktop_windows)),
        ])),
        Container(margin:const EdgeInsets.symmetric(horizontal:14),padding:const EdgeInsets.all(12),
          decoration:BoxDecoration(color:const Color(0xFF111A2B),borderRadius:BorderRadius.circular(16),border:Border.all(color:const Color(0xFF243149))),
          child:Column(children:[
            Row(children:[Icon(Icons.circle,size:9,color:connected?Colors.greenAccent:Colors.orange),const SizedBox(width:8),
              Expanded(child:Text(connected?'État : $status':'Serveur non connecté',style:const TextStyle(fontWeight:FontWeight.w600))),
              Text('${tasks.length} tâche(s)',style:const TextStyle(color:Colors.white54,fontSize:12))]),
            const SizedBox(height:10),Row(children:[
              Expanded(child:controlButton('Reprendre','run',Icons.play_arrow)),
              const SizedBox(width:6),Expanded(child:controlButton('Pause','pause',Icons.pause)),
              const SizedBox(width:6),Expanded(child:controlButton('Stop','stop',Icons.stop)),
            ])
          ])),
        if(error!=null) Padding(padding:const EdgeInsets.all(10),child:Text(error!,maxLines:2,overflow:TextOverflow.ellipsis,style:const TextStyle(color:Colors.orangeAccent,fontSize:11))),
        Expanded(child:RefreshIndicator(onRefresh:refresh,child:ListView(padding:const EdgeInsets.all(14),children:[
          if(messages.isEmpty) Padding(padding:const EdgeInsets.symmetric(vertical:48),child:Column(children:[
            Icon(agent=='NOVA'?Icons.code:Icons.desktop_windows,size:48,color:accent),
            const SizedBox(height:12),Text('Discussion $agent',style:const TextStyle(fontSize:19,fontWeight:FontWeight.bold)),
            const SizedBox(height:6),const Text('Décris une mission à confier à cet agent.',textAlign:TextAlign.center,style:TextStyle(color:Colors.white54))
          ])),
          ...messages.map((m)=>messageBubble(m)),
          if(pending.isNotEmpty) const Padding(padding:EdgeInsets.symmetric(vertical:10),child:Text('VALIDATIONS EN ATTENTE',style:TextStyle(color:Colors.amber,fontWeight:FontWeight.bold))),
          ...pending.map((t)=>reviewCard(t)),
          if(tasks.isNotEmpty) const Padding(padding:EdgeInsets.only(top:12,bottom:6),child:Text('ACTIVITÉ RÉCENTE',style:TextStyle(color:Colors.white54,fontWeight:FontWeight.bold,fontSize:11))),
          ...tasks.take(10).map((t)=>taskActivityCard(t))
        ]))),
        SafeArea(top:false,child:Padding(padding:const EdgeInsets.fromLTRB(12,8,12,10),child:Row(children:[
          Expanded(child:TextField(controller:input,minLines:1,maxLines:4,onSubmitted:(_)=>send(),decoration:InputDecoration(hintText:'Écrire à $agent...',filled:true,fillColor:const Color(0xFF111A2B),border:OutlineInputBorder(borderRadius:BorderRadius.circular(18))))),
          const SizedBox(width:8),SizedBox(height:48,width:48,child:FilledButton(onPressed:sending?null:send,style:FilledButton.styleFrom(backgroundColor:accent,padding:EdgeInsets.zero),child:sending?const SizedBox(width:18,height:18,child:CircularProgressIndicator(strokeWidth:2)):const Icon(Icons.send,color:Colors.black)))
        ])))
      ]));
  }

  Widget agentTab(String name,String subtitle,Color color,IconData icon) {
    final selected=agent==name;
    return InkWell(borderRadius:BorderRadius.circular(15),onTap:(){setState(()=>agent=name);refresh();},
      child:Container(padding:const EdgeInsets.all(12),decoration:BoxDecoration(color:selected?color.withOpacity(.14):const Color(0xFF111A2B),borderRadius:BorderRadius.circular(15),border:Border.all(color:selected?color:const Color(0xFF26334A))),
        child:Row(children:[Icon(icon,color:color),const SizedBox(width:8),Expanded(child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
          Text(name,style:TextStyle(fontWeight:FontWeight.bold,color:selected?color:Colors.white)),Text(subtitle,style:const TextStyle(fontSize:9,color:Colors.white54),maxLines:1,overflow:TextOverflow.ellipsis)
        ]))])));
  }

  Widget controlButton(String label,String command,IconData icon)=>OutlinedButton.icon(
    onPressed:connected?()=>control(command):null,icon:Icon(icon,size:15),label:Text(label,style:const TextStyle(fontSize:10)),
    style:OutlinedButton.styleFrom(padding:const EdgeInsets.symmetric(horizontal:3,vertical:8),foregroundColor:controlStatus==command?accent:Colors.white70));

  Widget messageBubble(dynamic m) {
    final role=(m['role']??'assistant').toString(), mine=role=='user', system=role=='system';
    return Align(alignment:system?Alignment.center:mine?Alignment.centerRight:Alignment.centerLeft,
      child:Container(constraints:const BoxConstraints(maxWidth:620),margin:const EdgeInsets.symmetric(vertical:5),padding:const EdgeInsets.all(12),
        decoration:BoxDecoration(color:system?const Color(0xFF332B1B):mine?accent.withOpacity(.17):const Color(0xFF151F31),borderRadius:BorderRadius.circular(15)),
        child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
          Text(system?'SYSTÈME':mine?'TOI':agent,style:TextStyle(fontSize:9,fontWeight:FontWeight.bold,color:system?Colors.amber:mine?accent:Colors.white54)),
          const SizedBox(height:5),SelectableText((m['content']??'').toString(),style:const TextStyle(fontSize:13,height:1.35))
        ])));
  }


  Widget taskActivityCard(dynamic t) {
    final status = (t['status'] ?? 'inconnu').toString();
    final result = (t['result'] ?? '').toString();
    final applied = status == 'applied_local' || status == 'apply_failed';
    final color = status == 'applied_local' ? Colors.greenAccent
        : status == 'apply_failed' ? Colors.redAccent
        : status == 'applying' ? Colors.amber : Colors.white54;
    return Card(
      color: const Color(0xFF111A2B),
      child: ExpansionTile(
        tilePadding: const EdgeInsets.symmetric(horizontal: 12),
        childrenPadding: const EdgeInsets.fromLTRB(12, 0, 12, 12),
        title: Text('Tâche #${t['id']}',
            style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 13)),
        subtitle: Text((t['prompt'] ?? '').toString(),
            maxLines: 2, overflow: TextOverflow.ellipsis,
            style: const TextStyle(fontSize: 11, color: Colors.white60)),
        trailing: Text(status, style: TextStyle(fontSize: 10, color: color)),
        children: [
          if (applied) ...[
            Row(children: [
              Icon(status == 'applied_local' ? Icons.check_circle : Icons.error,
                  size: 16, color: color),
              const SizedBox(width: 6),
              Expanded(child: Text(status == 'applied_local'
                  ? 'Patch appliqué dans une branche locale isolée.'
                  : 'Application impossible : consulte le détail ci-dessous.',
                  style: TextStyle(fontSize: 11, color: color))),
            ]),
            const SizedBox(height: 8),
          ],
          if (result.isNotEmpty)
            Container(
              width: double.infinity,
              padding: const EdgeInsets.all(9),
              decoration: BoxDecoration(
                color: const Color(0xFF080D18),
                borderRadius: BorderRadius.circular(8),
              ),
              child: SelectableText(result,
                  style: const TextStyle(fontSize: 11, height: 1.4)),
            )
          else
            const Text('Aucun résultat détaillé pour le moment.',
                style: TextStyle(fontSize: 11, color: Colors.white54)),
        ],
      ),
    );
  }

  Widget reviewCard(dynamic t) {
    final id = t['id'] as int;
    final raw = (t['result'] ?? '').toString();
    Map<String, dynamic>? proposal;
    try {
      final decoded = jsonDecode(raw);
      if (decoded is Map && decoded['status'] == 'needs_human_review' && decoded['files'] is List) {
        proposal = Map<String, dynamic>.from(decoded);
      }
    } catch (_) {}

    final files = (proposal?['files'] as List?) ?? const [];
    final risks = (proposal?['risks'] as List?) ?? const [];
    final canApprove = proposal != null && files.isNotEmpty;
    return Card(
      color: const Color(0xFF201D19),
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text('Tâche #$id', style: const TextStyle(color: Colors.amber, fontWeight: FontWeight.bold)),
          const SizedBox(height: 6),
          if (proposal == null)
            SelectableText(raw.isEmpty ? 'Proposition à examiner' : raw)
          else if (files.isEmpty)
            const Text(
              'Aucun patch exploitable à approuver. Consulte les risques ou relance la tâche.',
              style: TextStyle(color: Colors.amber, fontSize: 12),
            )
          else ...[
            Text((proposal['summary'] ?? 'Proposition sans résumé').toString(),
                style: const TextStyle(fontWeight: FontWeight.w600)),
            const SizedBox(height: 8),
            Text('${files.length} fichier(s) proposé(s)',
                style: const TextStyle(color: Colors.white70, fontSize: 12)),
            ...files.map((entry) {
              final file = entry is Map ? entry : const {};
              return ExpansionTile(
                tilePadding: EdgeInsets.zero,
                title: Text((file['path'] ?? 'Fichier inconnu').toString(),
                    style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600)),
                subtitle: Text((file['reason'] ?? '').toString(),
                    style: const TextStyle(fontSize: 11)),
                children: [
                  Container(
                    width: double.infinity,
                    padding: const EdgeInsets.all(8),
                    decoration: BoxDecoration(
                      color: const Color(0xFF0A101B),
                      borderRadius: BorderRadius.circular(8),
                    ),
                    child: SelectableText((file['diff'] ?? '').toString(),
                        style: const TextStyle(fontFamily: 'monospace', fontSize: 10)),
                  ),
                ],
              );
            }),
            if (risks.isNotEmpty) ...[
              const SizedBox(height: 6),
              const Text('Risques à vérifier', style: TextStyle(color: Colors.amber, fontWeight: FontWeight.w600)),
              ...risks.map((risk) => Text('• $risk', style: const TextStyle(fontSize: 11))),
            ],
          ],
          const SizedBox(height: 6),
          const Text('Après approbation, le worker applique le patch dans une branche locale isolée. Aucun push GitHub n’est effectué.',
              style: TextStyle(color: Colors.white54, fontSize: 10)),
          const SizedBox(height: 8),
          Wrap(spacing: 6, children: [
            FilledButton(
              onPressed: canApprove ? () => decide(id, 'approve') : null,
              child: const Text('Approuver'),
            ),
            OutlinedButton(onPressed: () => decide(id, 'reject'), child: const Text('Refuser')),
            TextButton(onPressed: () => decide(id, 'retry'), child: const Text('Réessayer')),
          ]),
        ]),
      ),
    );
  }
}

), '');
      token=t.text.trim();
      final p=await SharedPreferences.getInstance(); await p.setString('serverUrl',baseUrl); await p.setString('token',token);
      if(mounted) setState((){}); await refresh();
    }
    u.dispose(); t.dispose();
  }

  void snack(String s) { if(mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content:Text(s),behavior:SnackBarBehavior.floating)); }

  Map? get activeAgent { for(final a in agents) { if(a is Map && a['id']==agent) return a; } return null; }
  String get status => (activeAgent?['status'] ?? (connected?'idle':'hors ligne')).toString();
  String get controlStatus => (activeAgent?['control'] ?? 'run').toString();

  @override
  Widget build(BuildContext context) {
    final pending=tasks.where((t)=>t is Map && t['status']=='needs_review').toList();
    return Scaffold(
      appBar:AppBar(title:const Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
        Text('NOVA AGENT',style:TextStyle(fontWeight:FontWeight.w900,letterSpacing:1.2)),
        Text('CENTRE DE CONTRÔLE',style:TextStyle(fontSize:10,color:Colors.white54,letterSpacing:1.4))]),
        actions:[IconButton(onPressed:()=>refresh(),icon:const Icon(Icons.refresh)),IconButton(onPressed:settings,icon:const Icon(Icons.settings))]),
      body:Column(children:[
        Padding(padding:const EdgeInsets.fromLTRB(14,8,14,12),child:Row(children:[
          Expanded(child:agentTab('NOVA','Langage & compilateur',Colors.lightBlue,Icons.code)),
          const SizedBox(width:10),Expanded(child:agentTab('NOVAOS','Système',const Color(0xFFAA83FF),Icons.desktop_windows)),
        ])),
        Container(margin:const EdgeInsets.symmetric(horizontal:14),padding:const EdgeInsets.all(12),
          decoration:BoxDecoration(color:const Color(0xFF111A2B),borderRadius:BorderRadius.circular(16),border:Border.all(color:const Color(0xFF243149))),
          child:Column(children:[
            Row(children:[Icon(Icons.circle,size:9,color:connected?Colors.greenAccent:Colors.orange),const SizedBox(width:8),
              Expanded(child:Text(connected?'État : $status':'Serveur non connecté',style:const TextStyle(fontWeight:FontWeight.w600))),
              Text('${tasks.length} tâche(s)',style:const TextStyle(color:Colors.white54,fontSize:12))]),
            const SizedBox(height:10),Row(children:[
              Expanded(child:controlButton('Reprendre','run',Icons.play_arrow)),
              const SizedBox(width:6),Expanded(child:controlButton('Pause','pause',Icons.pause)),
              const SizedBox(width:6),Expanded(child:controlButton('Stop','stop',Icons.stop)),
            ])
          ])),
        if(error!=null) Padding(padding:const EdgeInsets.all(10),child:Text(error!,maxLines:2,overflow:TextOverflow.ellipsis,style:const TextStyle(color:Colors.orangeAccent,fontSize:11))),
        Expanded(child:RefreshIndicator(onRefresh:refresh,child:ListView(padding:const EdgeInsets.all(14),children:[
          if(messages.isEmpty) Padding(padding:const EdgeInsets.symmetric(vertical:48),child:Column(children:[
            Icon(agent=='NOVA'?Icons.code:Icons.desktop_windows,size:48,color:accent),
            const SizedBox(height:12),Text('Discussion $agent',style:const TextStyle(fontSize:19,fontWeight:FontWeight.bold)),
            const SizedBox(height:6),const Text('Décris une mission à confier à cet agent.',textAlign:TextAlign.center,style:TextStyle(color:Colors.white54))
          ])),
          ...messages.map((m)=>messageBubble(m)),
          if(pending.isNotEmpty) const Padding(padding:EdgeInsets.symmetric(vertical:10),child:Text('VALIDATIONS EN ATTENTE',style:TextStyle(color:Colors.amber,fontWeight:FontWeight.bold))),
          ...pending.map((t)=>reviewCard(t)),
          if(tasks.isNotEmpty) const Padding(padding:EdgeInsets.only(top:12,bottom:6),child:Text('ACTIVITÉ RÉCENTE',style:TextStyle(color:Colors.white54,fontWeight:FontWeight.bold,fontSize:11))),
          ...tasks.take(10).map((t)=>taskActivityCard(t))
        ]))),
        SafeArea(top:false,child:Padding(padding:const EdgeInsets.fromLTRB(12,8,12,10),child:Row(children:[
          Expanded(child:TextField(controller:input,minLines:1,maxLines:4,onSubmitted:(_)=>send(),decoration:InputDecoration(hintText:'Écrire à $agent...',filled:true,fillColor:const Color(0xFF111A2B),border:OutlineInputBorder(borderRadius:BorderRadius.circular(18))))),
          const SizedBox(width:8),SizedBox(height:48,width:48,child:FilledButton(onPressed:sending?null:send,style:FilledButton.styleFrom(backgroundColor:accent,padding:EdgeInsets.zero),child:sending?const SizedBox(width:18,height:18,child:CircularProgressIndicator(strokeWidth:2)):const Icon(Icons.send,color:Colors.black)))
        ])))
      ]));
  }

  Widget agentTab(String name,String subtitle,Color color,IconData icon) {
    final selected=agent==name;
    return InkWell(borderRadius:BorderRadius.circular(15),onTap:(){setState(()=>agent=name);refresh();},
      child:Container(padding:const EdgeInsets.all(12),decoration:BoxDecoration(color:selected?color.withOpacity(.14):const Color(0xFF111A2B),borderRadius:BorderRadius.circular(15),border:Border.all(color:selected?color:const Color(0xFF26334A))),
        child:Row(children:[Icon(icon,color:color),const SizedBox(width:8),Expanded(child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
          Text(name,style:TextStyle(fontWeight:FontWeight.bold,color:selected?color:Colors.white)),Text(subtitle,style:const TextStyle(fontSize:9,color:Colors.white54),maxLines:1,overflow:TextOverflow.ellipsis)
        ]))])));
  }

  Widget controlButton(String label,String command,IconData icon)=>OutlinedButton.icon(
    onPressed:connected?()=>control(command):null,icon:Icon(icon,size:15),label:Text(label,style:const TextStyle(fontSize:10)),
    style:OutlinedButton.styleFrom(padding:const EdgeInsets.symmetric(horizontal:3,vertical:8),foregroundColor:controlStatus==command?accent:Colors.white70));

  Widget messageBubble(dynamic m) {
    final role=(m['role']??'assistant').toString(), mine=role=='user', system=role=='system';
    return Align(alignment:system?Alignment.center:mine?Alignment.centerRight:Alignment.centerLeft,
      child:Container(constraints:const BoxConstraints(maxWidth:620),margin:const EdgeInsets.symmetric(vertical:5),padding:const EdgeInsets.all(12),
        decoration:BoxDecoration(color:system?const Color(0xFF332B1B):mine?accent.withOpacity(.17):const Color(0xFF151F31),borderRadius:BorderRadius.circular(15)),
        child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
          Text(system?'SYSTÈME':mine?'TOI':agent,style:TextStyle(fontSize:9,fontWeight:FontWeight.bold,color:system?Colors.amber:mine?accent:Colors.white54)),
          const SizedBox(height:5),SelectableText((m['content']??'').toString(),style:const TextStyle(fontSize:13,height:1.35))
        ])));
  }


  Widget taskActivityCard(dynamic t) {
    final status = (t['status'] ?? 'inconnu').toString();
    final result = (t['result'] ?? '').toString();
    final applied = status == 'applied_local' || status == 'apply_failed';
    final color = status == 'applied_local' ? Colors.greenAccent
        : status == 'apply_failed' ? Colors.redAccent
        : status == 'applying' ? Colors.amber : Colors.white54;
    return Card(
      color: const Color(0xFF111A2B),
      child: ExpansionTile(
        tilePadding: const EdgeInsets.symmetric(horizontal: 12),
        childrenPadding: const EdgeInsets.fromLTRB(12, 0, 12, 12),
        title: Text('Tâche #${t['id']}',
            style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 13)),
        subtitle: Text((t['prompt'] ?? '').toString(),
            maxLines: 2, overflow: TextOverflow.ellipsis,
            style: const TextStyle(fontSize: 11, color: Colors.white60)),
        trailing: Text(status, style: TextStyle(fontSize: 10, color: color)),
        children: [
          if (applied) ...[
            Row(children: [
              Icon(status == 'applied_local' ? Icons.check_circle : Icons.error,
                  size: 16, color: color),
              const SizedBox(width: 6),
              Expanded(child: Text(status == 'applied_local'
                  ? 'Patch appliqué dans une branche locale isolée.'
                  : 'Application impossible : consulte le détail ci-dessous.',
                  style: TextStyle(fontSize: 11, color: color))),
            ]),
            const SizedBox(height: 8),
          ],
          if (result.isNotEmpty)
            Container(
              width: double.infinity,
              padding: const EdgeInsets.all(9),
              decoration: BoxDecoration(
                color: const Color(0xFF080D18),
                borderRadius: BorderRadius.circular(8),
              ),
              child: SelectableText(result,
                  style: const TextStyle(fontSize: 11, height: 1.4)),
            )
          else
            const Text('Aucun résultat détaillé pour le moment.',
                style: TextStyle(fontSize: 11, color: Colors.white54)),
        ],
      ),
    );
  }

  Widget reviewCard(dynamic t) {
    final id = t['id'] as int;
    final raw = (t['result'] ?? '').toString();
    Map<String, dynamic>? proposal;
    try {
      final decoded = jsonDecode(raw);
      if (decoded is Map && decoded['status'] == 'needs_human_review' && decoded['files'] is List) {
        proposal = Map<String, dynamic>.from(decoded);
      }
    } catch (_) {}

    final files = (proposal?['files'] as List?) ?? const [];
    final risks = (proposal?['risks'] as List?) ?? const [];
    final canApprove = proposal != null && files.isNotEmpty;
    return Card(
      color: const Color(0xFF201D19),
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text('Tâche #$id', style: const TextStyle(color: Colors.amber, fontWeight: FontWeight.bold)),
          const SizedBox(height: 6),
          if (proposal == null)
            SelectableText(raw.isEmpty ? 'Proposition à examiner' : raw)
          else if (files.isEmpty)
            const Text(
              'Aucun patch exploitable à approuver. Consulte les risques ou relance la tâche.',
              style: TextStyle(color: Colors.amber, fontSize: 12),
            )
          else ...[
            Text((proposal['summary'] ?? 'Proposition sans résumé').toString(),
                style: const TextStyle(fontWeight: FontWeight.w600)),
            const SizedBox(height: 8),
            Text('${files.length} fichier(s) proposé(s)',
                style: const TextStyle(color: Colors.white70, fontSize: 12)),
            ...files.map((entry) {
              final file = entry is Map ? entry : const {};
              return ExpansionTile(
                tilePadding: EdgeInsets.zero,
                title: Text((file['path'] ?? 'Fichier inconnu').toString(),
                    style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600)),
                subtitle: Text((file['reason'] ?? '').toString(),
                    style: const TextStyle(fontSize: 11)),
                children: [
                  Container(
                    width: double.infinity,
                    padding: const EdgeInsets.all(8),
                    decoration: BoxDecoration(
                      color: const Color(0xFF0A101B),
                      borderRadius: BorderRadius.circular(8),
                    ),
                    child: SelectableText((file['diff'] ?? '').toString(),
                        style: const TextStyle(fontFamily: 'monospace', fontSize: 10)),
                  ),
                ],
              );
            }),
            if (risks.isNotEmpty) ...[
              const SizedBox(height: 6),
              const Text('Risques à vérifier', style: TextStyle(color: Colors.amber, fontWeight: FontWeight.w600)),
              ...risks.map((risk) => Text('• $risk', style: const TextStyle(fontSize: 11))),
            ],
          ],
          const SizedBox(height: 6),
          const Text('Après approbation, le worker applique le patch dans une branche locale isolée. Aucun push GitHub n’est effectué.',
              style: TextStyle(color: Colors.white54, fontSize: 10)),
          const SizedBox(height: 8),
          Wrap(spacing: 6, children: [
            FilledButton(
              onPressed: canApprove ? () => decide(id, 'approve') : null,
              child: const Text('Approuver'),
            ),
            OutlinedButton(onPressed: () => decide(id, 'reject'), child: const Text('Refuser')),
            TextButton(onPressed: () => decide(id, 'retry'), child: const Text('Réessayer')),
          ]),
        ]),
      ),
    );
  }
}

), '');
  String? validateServerUrl(String value) {
    final parsed = Uri.tryParse(value.trim());
    if (parsed == null || !parsed.hasScheme ||
        !['http', 'https'].contains(parsed.scheme.toLowerCase()) ||
        parsed.host.isEmpty || parsed.userInfo.isNotEmpty ||
        parsed.hasQuery || parsed.hasFragment) {
      return 'Adresse invalide. Exemple : http://192.168.1.20:8787';
    }
    return null;
  }
  Map<String,String> get headers => {'X-Agent-Token': token, 'Content-Type': 'application/json'};

  @override
  void initState() { super.initState(); load(); }

  Future<void> load() async {
    final p = await SharedPreferences.getInstance();
    baseUrl = p.getString('serverUrl') ?? '';
    token = p.getString('token') ?? '';
    if (mounted) setState(() {});
    await refresh();
    timer = Timer.periodic(const Duration(seconds: 6), (_) => refresh(silent: true));
  }

  @override
  void dispose() { timer?.cancel(); input.dispose(); super.dispose(); }

  Future<dynamic> api(String method, String path, {Object? body}) async {
    final req = http.Request(method, Uri.parse('$url$path'))..headers.addAll(headers);
    if (body != null) req.body = jsonEncode(body);
    final res = await http.Response.fromStream(await req.send().timeout(const Duration(seconds: 15)));
    if (res.statusCode < 200 || res.statusCode >= 300) throw Exception('HTTP ${res.statusCode}: ${res.body}');
    return res.body.isEmpty ? null : jsonDecode(res.body);
  }

  Future<void> refresh({bool silent = false}) async {
    if (busy || url.isEmpty || token.isEmpty) { if (!silent && mounted) setState(() { connected = false; }); return; }
    busy = true;
    try {
      final r = await Future.wait([api('GET','/agents'), api('GET','/messages/$agent'), api('GET','/tasks?agent=$agent')]);
      if (!mounted) return;
      setState(() { agents = r[0] as List; messages = r[1] as List; tasks = r[2] as List; connected = true; error = null; });
    } catch (e) {
      if (mounted) setState(() { connected = false; error = e.toString().replaceFirst('Exception: ',''); });
    } finally { busy = false; }
  }

  Future<void> send() async {
    final text = input.text.trim();
    if (text.isEmpty || sending) return;
    if (url.isEmpty || token.isEmpty) { await settings(); return; }
    setState(() => sending = true); input.clear();
    try { await api('POST','/tasks',body:{'agent':agent,'prompt':text}); await refresh(); }
    catch(e) { input.text = text; snack(e.toString()); }
    finally { if(mounted) setState(() => sending = false); }
  }

  Future<void> control(String status) async {
    try { await api('POST','/agents/$agent/control',body:{'status':status}); await refresh(); snack('Commande envoyée.'); }
    catch(e) { snack(e.toString()); }
  }

  Future<void> decide(int id, String decision) async {
    try { await api('POST','/tasks/$id/decision',body:{'decision':decision}); await refresh(); snack('Décision envoyée.'); }
    catch(e) { snack(e.toString()); }
  }

  Future<void> settings() async {
    final u = TextEditingController(text: baseUrl), t = TextEditingController(text: token);
    final ok = await showModalBottomSheet<bool>(context:context, isScrollControlled:true,
      builder:(ctx)=>Padding(padding:EdgeInsets.fromLTRB(20,20,20,MediaQuery.of(ctx).viewInsets.bottom+24),
        child:Column(mainAxisSize:MainAxisSize.min,crossAxisAlignment:CrossAxisAlignment.start,children:[
          const Text('Connexion au serveur',style:TextStyle(fontSize:20,fontWeight:FontWeight.bold)),
          const SizedBox(height:12), TextField(controller:u,decoration:const InputDecoration(labelText:'URL du serveur',hintText:'http://192.168.1.20:8787')),
          const SizedBox(height:10), TextField(controller:t,obscureText:true,decoration:const InputDecoration(labelText:'Jeton d’accès')),
          const SizedBox(height:16), SizedBox(width:double.infinity,child:FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Enregistrer'))),
        ])));
    if(ok==true) {
      baseUrl=u.text.trim(); token=t.text.trim();
      final p=await SharedPreferences.getInstance(); await p.setString('serverUrl',baseUrl); await p.setString('token',token);
      if(mounted) setState((){}); await refresh();
    }
    u.dispose(); t.dispose();
  }

  void snack(String s) { if(mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content:Text(s),behavior:SnackBarBehavior.floating)); }

  Map? get activeAgent { for(final a in agents) { if(a is Map && a['id']==agent) return a; } return null; }
  String get status => (activeAgent?['status'] ?? (connected?'idle':'hors ligne')).toString();
  String get controlStatus => (activeAgent?['control'] ?? 'run').toString();

  @override
  Widget build(BuildContext context) {
    final pending=tasks.where((t)=>t is Map && t['status']=='needs_review').toList();
    return Scaffold(
      appBar:AppBar(title:const Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
        Text('NOVA AGENT',style:TextStyle(fontWeight:FontWeight.w900,letterSpacing:1.2)),
        Text('CENTRE DE CONTRÔLE',style:TextStyle(fontSize:10,color:Colors.white54,letterSpacing:1.4))]),
        actions:[IconButton(onPressed:()=>refresh(),icon:const Icon(Icons.refresh)),IconButton(onPressed:settings,icon:const Icon(Icons.settings))]),
      body:Column(children:[
        Padding(padding:const EdgeInsets.fromLTRB(14,8,14,12),child:Row(children:[
          Expanded(child:agentTab('NOVA','Langage & compilateur',Colors.lightBlue,Icons.code)),
          const SizedBox(width:10),Expanded(child:agentTab('NOVAOS','Système',const Color(0xFFAA83FF),Icons.desktop_windows)),
        ])),
        Container(margin:const EdgeInsets.symmetric(horizontal:14),padding:const EdgeInsets.all(12),
          decoration:BoxDecoration(color:const Color(0xFF111A2B),borderRadius:BorderRadius.circular(16),border:Border.all(color:const Color(0xFF243149))),
          child:Column(children:[
            Row(children:[Icon(Icons.circle,size:9,color:connected?Colors.greenAccent:Colors.orange),const SizedBox(width:8),
              Expanded(child:Text(connected?'État : $status':'Serveur non connecté',style:const TextStyle(fontWeight:FontWeight.w600))),
              Text('${tasks.length} tâche(s)',style:const TextStyle(color:Colors.white54,fontSize:12))]),
            const SizedBox(height:10),Row(children:[
              Expanded(child:controlButton('Reprendre','run',Icons.play_arrow)),
              const SizedBox(width:6),Expanded(child:controlButton('Pause','pause',Icons.pause)),
              const SizedBox(width:6),Expanded(child:controlButton('Stop','stop',Icons.stop)),
            ])
          ])),
        if(error!=null) Padding(padding:const EdgeInsets.all(10),child:Text(error!,maxLines:2,overflow:TextOverflow.ellipsis,style:const TextStyle(color:Colors.orangeAccent,fontSize:11))),
        Expanded(child:RefreshIndicator(onRefresh:refresh,child:ListView(padding:const EdgeInsets.all(14),children:[
          if(messages.isEmpty) Padding(padding:const EdgeInsets.symmetric(vertical:48),child:Column(children:[
            Icon(agent=='NOVA'?Icons.code:Icons.desktop_windows,size:48,color:accent),
            const SizedBox(height:12),Text('Discussion $agent',style:const TextStyle(fontSize:19,fontWeight:FontWeight.bold)),
            const SizedBox(height:6),const Text('Décris une mission à confier à cet agent.',textAlign:TextAlign.center,style:TextStyle(color:Colors.white54))
          ])),
          ...messages.map((m)=>messageBubble(m)),
          if(pending.isNotEmpty) const Padding(padding:EdgeInsets.symmetric(vertical:10),child:Text('VALIDATIONS EN ATTENTE',style:TextStyle(color:Colors.amber,fontWeight:FontWeight.bold))),
          ...pending.map((t)=>reviewCard(t)),
          if(tasks.isNotEmpty) const Padding(padding:EdgeInsets.only(top:12,bottom:6),child:Text('ACTIVITÉ RÉCENTE',style:TextStyle(color:Colors.white54,fontWeight:FontWeight.bold,fontSize:11))),
          ...tasks.take(10).map((t)=>taskActivityCard(t))
        ]))),
        SafeArea(top:false,child:Padding(padding:const EdgeInsets.fromLTRB(12,8,12,10),child:Row(children:[
          Expanded(child:TextField(controller:input,minLines:1,maxLines:4,onSubmitted:(_)=>send(),decoration:InputDecoration(hintText:'Écrire à $agent...',filled:true,fillColor:const Color(0xFF111A2B),border:OutlineInputBorder(borderRadius:BorderRadius.circular(18))))),
          const SizedBox(width:8),SizedBox(height:48,width:48,child:FilledButton(onPressed:sending?null:send,style:FilledButton.styleFrom(backgroundColor:accent,padding:EdgeInsets.zero),child:sending?const SizedBox(width:18,height:18,child:CircularProgressIndicator(strokeWidth:2)):const Icon(Icons.send,color:Colors.black)))
        ])))
      ]));
  }

  Widget agentTab(String name,String subtitle,Color color,IconData icon) {
    final selected=agent==name;
    return InkWell(borderRadius:BorderRadius.circular(15),onTap:(){setState(()=>agent=name);refresh();},
      child:Container(padding:const EdgeInsets.all(12),decoration:BoxDecoration(color:selected?color.withOpacity(.14):const Color(0xFF111A2B),borderRadius:BorderRadius.circular(15),border:Border.all(color:selected?color:const Color(0xFF26334A))),
        child:Row(children:[Icon(icon,color:color),const SizedBox(width:8),Expanded(child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
          Text(name,style:TextStyle(fontWeight:FontWeight.bold,color:selected?color:Colors.white)),Text(subtitle,style:const TextStyle(fontSize:9,color:Colors.white54),maxLines:1,overflow:TextOverflow.ellipsis)
        ]))])));
  }

  Widget controlButton(String label,String command,IconData icon)=>OutlinedButton.icon(
    onPressed:connected?()=>control(command):null,icon:Icon(icon,size:15),label:Text(label,style:const TextStyle(fontSize:10)),
    style:OutlinedButton.styleFrom(padding:const EdgeInsets.symmetric(horizontal:3,vertical:8),foregroundColor:controlStatus==command?accent:Colors.white70));

  Widget messageBubble(dynamic m) {
    final role=(m['role']??'assistant').toString(), mine=role=='user', system=role=='system';
    return Align(alignment:system?Alignment.center:mine?Alignment.centerRight:Alignment.centerLeft,
      child:Container(constraints:const BoxConstraints(maxWidth:620),margin:const EdgeInsets.symmetric(vertical:5),padding:const EdgeInsets.all(12),
        decoration:BoxDecoration(color:system?const Color(0xFF332B1B):mine?accent.withOpacity(.17):const Color(0xFF151F31),borderRadius:BorderRadius.circular(15)),
        child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
          Text(system?'SYSTÈME':mine?'TOI':agent,style:TextStyle(fontSize:9,fontWeight:FontWeight.bold,color:system?Colors.amber:mine?accent:Colors.white54)),
          const SizedBox(height:5),SelectableText((m['content']??'').toString(),style:const TextStyle(fontSize:13,height:1.35))
        ])));
  }


  Widget taskActivityCard(dynamic t) {
    final status = (t['status'] ?? 'inconnu').toString();
    final result = (t['result'] ?? '').toString();
    final applied = status == 'applied_local' || status == 'apply_failed';
    final color = status == 'applied_local' ? Colors.greenAccent
        : status == 'apply_failed' ? Colors.redAccent
        : status == 'applying' ? Colors.amber : Colors.white54;
    return Card(
      color: const Color(0xFF111A2B),
      child: ExpansionTile(
        tilePadding: const EdgeInsets.symmetric(horizontal: 12),
        childrenPadding: const EdgeInsets.fromLTRB(12, 0, 12, 12),
        title: Text('Tâche #${t['id']}',
            style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 13)),
        subtitle: Text((t['prompt'] ?? '').toString(),
            maxLines: 2, overflow: TextOverflow.ellipsis,
            style: const TextStyle(fontSize: 11, color: Colors.white60)),
        trailing: Text(status, style: TextStyle(fontSize: 10, color: color)),
        children: [
          if (applied) ...[
            Row(children: [
              Icon(status == 'applied_local' ? Icons.check_circle : Icons.error,
                  size: 16, color: color),
              const SizedBox(width: 6),
              Expanded(child: Text(status == 'applied_local'
                  ? 'Patch appliqué dans une branche locale isolée.'
                  : 'Application impossible : consulte le détail ci-dessous.',
                  style: TextStyle(fontSize: 11, color: color))),
            ]),
            const SizedBox(height: 8),
          ],
          if (result.isNotEmpty)
            Container(
              width: double.infinity,
              padding: const EdgeInsets.all(9),
              decoration: BoxDecoration(
                color: const Color(0xFF080D18),
                borderRadius: BorderRadius.circular(8),
              ),
              child: SelectableText(result,
                  style: const TextStyle(fontSize: 11, height: 1.4)),
            )
          else
            const Text('Aucun résultat détaillé pour le moment.',
                style: TextStyle(fontSize: 11, color: Colors.white54)),
        ],
      ),
    );
  }

  Widget reviewCard(dynamic t) {
    final id = t['id'] as int;
    final raw = (t['result'] ?? '').toString();
    Map<String, dynamic>? proposal;
    try {
      final decoded = jsonDecode(raw);
      if (decoded is Map && decoded['status'] == 'needs_human_review' && decoded['files'] is List) {
        proposal = Map<String, dynamic>.from(decoded);
      }
    } catch (_) {}

    final files = (proposal?['files'] as List?) ?? const [];
    final risks = (proposal?['risks'] as List?) ?? const [];
    final canApprove = proposal != null && files.isNotEmpty;
    return Card(
      color: const Color(0xFF201D19),
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text('Tâche #$id', style: const TextStyle(color: Colors.amber, fontWeight: FontWeight.bold)),
          const SizedBox(height: 6),
          if (proposal == null)
            SelectableText(raw.isEmpty ? 'Proposition à examiner' : raw)
          else if (files.isEmpty)
            const Text(
              'Aucun patch exploitable à approuver. Consulte les risques ou relance la tâche.',
              style: TextStyle(color: Colors.amber, fontSize: 12),
            )
          else ...[
            Text((proposal['summary'] ?? 'Proposition sans résumé').toString(),
                style: const TextStyle(fontWeight: FontWeight.w600)),
            const SizedBox(height: 8),
            Text('${files.length} fichier(s) proposé(s)',
                style: const TextStyle(color: Colors.white70, fontSize: 12)),
            ...files.map((entry) {
              final file = entry is Map ? entry : const {};
              return ExpansionTile(
                tilePadding: EdgeInsets.zero,
                title: Text((file['path'] ?? 'Fichier inconnu').toString(),
                    style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600)),
                subtitle: Text((file['reason'] ?? '').toString(),
                    style: const TextStyle(fontSize: 11)),
                children: [
                  Container(
                    width: double.infinity,
                    padding: const EdgeInsets.all(8),
                    decoration: BoxDecoration(
                      color: const Color(0xFF0A101B),
                      borderRadius: BorderRadius.circular(8),
                    ),
                    child: SelectableText((file['diff'] ?? '').toString(),
                        style: const TextStyle(fontFamily: 'monospace', fontSize: 10)),
                  ),
                ],
              );
            }),
            if (risks.isNotEmpty) ...[
              const SizedBox(height: 6),
              const Text('Risques à vérifier', style: TextStyle(color: Colors.amber, fontWeight: FontWeight.w600)),
              ...risks.map((risk) => Text('• $risk', style: const TextStyle(fontSize: 11))),
            ],
          ],
          const SizedBox(height: 6),
          const Text('Après approbation, le worker applique le patch dans une branche locale isolée. Aucun push GitHub n’est effectué.',
              style: TextStyle(color: Colors.white54, fontSize: 10)),
          const SizedBox(height: 8),
          Wrap(spacing: 6, children: [
            FilledButton(
              onPressed: canApprove ? () => decide(id, 'approve') : null,
              child: const Text('Approuver'),
            ),
            OutlinedButton(onPressed: () => decide(id, 'reject'), child: const Text('Refuser')),
            TextButton(onPressed: () => decide(id, 'retry'), child: const Text('Réessayer')),
          ]),
        ]),
      ),
    );
  }
}

