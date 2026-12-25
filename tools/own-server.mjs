// The web server a check looks at. It has to be the check's own: one that an earlier run left on the port would answer
// for another copy of the site, and the check would pass on that. Only this server's word that it is up will do.
import {spawn} from 'node:child_process';

export async function ownServer(port,cwd=process.cwd()){
 const server=spawn('python3',['-u','-m','http.server',String(port),'--bind','127.0.0.1'],{cwd,stdio:['ignore','pipe','ignore']});
 await new Promise((up,down)=>{
  server.stdout.once('data',up);server.once('error',down);
  server.once('exit',()=>down(new Error(`port ${port} is held by another server`)));
 });
 server.stdout.resume();
 return server;
}
